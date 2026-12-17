package com.xiaojie.artcraftlauncher;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Foreground-service downloader. Downloads survive the launcher being
 * backgrounded, the screen turning off, the activity being destroyed and
 * (via persisted state + Range resume) process death. Only an explicit
 * cancel stops a download.
 */
public class DownloadService extends Service {
    public static final String ACTION_START = "com.xiaojie.artcraftlauncher.START";
    public static final String ACTION_CANCEL = "com.xiaojie.artcraftlauncher.CANCEL";
    public static final String EXTRA_ID = "id";
    public static final String EXTRA_NAME = "name";
    public static final String EXTRA_URL = "url";
    public static final String EXTRA_SIZE = "size";
    public static final String EXTRA_VERSION = "version";

    public static final int ST_RUNNING = 0;
    public static final int ST_DONE = 1;
    public static final int ST_FAILED = 2;

    private static final String CHANNEL = "downloads";
    private static final int FG_ID = 1000;

    public static class Task {
        public String id, name, url, versionName;
        public long total, done, updatedAt;
        public int status = ST_RUNNING;
        public volatile boolean cancelled;
        public int percent() {
            return total > 0 ? (int) Math.min(100, done * 100 / total) : 0;
        }
    }

    public interface Listener { void onDownloadsChanged(); }

    private static final Map<String, Task> TASKS = new LinkedHashMap<>();
    private static Listener listener;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    public static void setListener(Listener l) { listener = l; }

    public static synchronized List<Task> snapshot(Context ctx) {
        if (TASKS.isEmpty()) loadPersisted(ctx);
        return new ArrayList<>(TASKS.values());
    }

    public static synchronized Task task(Context ctx, String id) {
        if (TASKS.isEmpty()) loadPersisted(ctx);
        return TASKS.get(id);
    }

    public static File downloadDir(Context ctx) {
        File dir = new File(ctx.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS),
                "ArtCraft");
        if (!dir.exists()) dir.mkdirs();
        return dir;
    }

    public static File apkFile(Context ctx, String name) {
        return new File(downloadDir(ctx), name + "-zh50.apk");
    }

    /** Forget a finished/failed task (after its package is deleted) so the
     *  card button reverts to 下载/打开/更新. Running tasks are untouched. */
    public static synchronized void removeTask(Context ctx, String id) {
        if (TASKS.isEmpty()) loadPersisted(ctx);
        Task t = TASKS.get(id);
        if (t != null && t.status != ST_RUNNING) {
            TASKS.remove(id);
            persistLocked(ctx);
        }
    }

    /** Total bytes of downloaded packages (.apk + .part) on disk. */
    public static long totalPackageBytes(Context ctx) {
        long sum = 0;
        File[] files = downloadDir(ctx).listFiles();
        if (files != null) for (File f : files) {
            String n = f.getName();
            if (n.endsWith(".apk") || n.endsWith(".apk.part")) sum += f.length();
        }
        return sum;
    }

    private ExecutorService pool;
    private PowerManager.WakeLock wakeLock;

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public void onCreate() {
        super.onCreate();
        pool = Executors.newFixedThreadPool(3);
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, "下载",
                    NotificationManager.IMPORTANCE_LOW);
            ch.setDescription("ArtCraft 软件下载进度");
            nm.createNotificationChannel(ch);
        }
        synchronized (DownloadService.class) { loadPersisted(this); }
        startForegroundWith(summaryNotification());
        // resume anything left incomplete by process death / reboot of service
        List<Task> resume = new ArrayList<>();
        synchronized (DownloadService.class) {
            for (Task t : TASKS.values()) if (t.status == ST_RUNNING) resume.add(t);
        }
        for (Task t : resume) submit(t);
        if (resume.isEmpty()) maybeStop();
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACTION_START.equals(intent.getAction())) {
            final Task t = new Task();
            t.id = intent.getStringExtra(EXTRA_ID);
            t.name = intent.getStringExtra(EXTRA_NAME);
            t.url = intent.getStringExtra(EXTRA_URL);
            t.versionName = intent.getStringExtra(EXTRA_VERSION);
            t.total = intent.getLongExtra(EXTRA_SIZE, 0);
            t.updatedAt = System.currentTimeMillis();
            synchronized (DownloadService.class) {
                Task old = TASKS.get(t.id);
                if (old != null && old.status == ST_RUNNING) {
                    return START_STICKY; // already downloading
                }
                TASKS.put(t.id, t);
                persistLocked(this);
            }
            startForegroundWith(summaryNotification());
            submit(t);
            notifyListener();
        } else if (intent != null && ACTION_CANCEL.equals(intent.getAction())) {
            String id = intent.getStringExtra(EXTRA_ID);
            Task t;
            synchronized (DownloadService.class) {
                t = TASKS.remove(id);
                persistLocked(this);
            }
            if (t != null) {
                t.cancelled = true;
                new File(apkFile(this, t.name).getAbsolutePath() + ".part").delete();
                cancelNotification(t);
            }
            notifyListener();
            maybeStop();
        }
        return START_STICKY;
    }

    private void submit(final Task t) {
        acquireWakeLock();
        pool.execute(new Runnable() {
            @Override public void run() { downloadWithRetry(t); }
        });
    }

    private void downloadWithRetry(Task t) {
        int attempts = 0;
        while (!t.cancelled) {
            try {
                downloadOnce(t);
                if (t.cancelled) return;
                File part = new File(apkFile(this, t.name).getAbsolutePath() + ".part");
                File dest = apkFile(this, t.name);
                if (dest.exists()) dest.delete();
                if (!part.renameTo(dest)) throw new java.io.IOException("rename failed");
                t.done = dest.length();
                if (t.total <= 0) t.total = t.done;
                t.status = ST_DONE;
                t.updatedAt = System.currentTimeMillis();
                synchronized (DownloadService.class) { persistLocked(this); }
                showDoneNotification(t);
                notifyListener();
                maybeStop();
                return;
            } catch (Exception e) {
                if (t.cancelled) return;
                attempts++;
                if (attempts >= 6) {
                    t.status = ST_FAILED;
                    t.updatedAt = System.currentTimeMillis();
                    synchronized (DownloadService.class) { persistLocked(this); }
                    showFailedNotification(t);
                    notifyListener();
                    maybeStop();
                    return;
                }
                try { Thread.sleep(Math.min(30000, 3000L * attempts)); }
                catch (InterruptedException ignored) { }
            }
        }
    }

    private void downloadOnce(Task t) throws Exception {
        File part = new File(apkFile(this, t.name).getAbsolutePath() + ".part");
        long have = part.exists() ? part.length() : 0;
        if (t.total > 0 && have >= t.total) { t.done = have; return; }
        HttpURLConnection c = (HttpURLConnection) new URL(t.url).openConnection();
        c.setConnectTimeout(20000);
        c.setReadTimeout(60000);
        c.setInstanceFollowRedirects(true);
        c.setRequestProperty("User-Agent", "ArtCraftLauncher/0.3.2");
        if (have > 0) c.setRequestProperty("Range", "bytes=" + have + "-");
        int code = c.getResponseCode();
        boolean append = false;
        if (code == 206) {
            append = true;
            String range = c.getHeaderField("Content-Range");
            if (range != null && range.contains("/")) {
                try {
                    long total = Long.parseLong(range.substring(range.indexOf('/') + 1).trim());
                    if (total > 0) t.total = total;
                } catch (Exception ignored) { }
            }
        } else if (code == 200) {
            have = 0;
            long len = c.getContentLengthLong();
            if (len > 0) t.total = len;
        } else {
            c.disconnect();
            throw new java.io.IOException("HTTP " + code);
        }
        t.done = have;
        InputStream in = c.getInputStream();
        OutputStream out = new FileOutputStream(part, append);
        byte[] buf = new byte[65536];
        int n;
        long lastNotify = 0;
        while ((n = in.read(buf)) > 0) {
            if (t.cancelled) {
                out.close(); in.close(); c.disconnect();
                return;
            }
            out.write(buf, 0, n);
            t.done += n;
            long now = System.currentTimeMillis();
            if (now - lastNotify > 700) {
                lastNotify = now;
                showProgressNotification(t);
                updateSummary();
                synchronized (DownloadService.class) { persistLocked(this); }
                notifyListener();
            }
        }
        out.flush();
        out.close();
        in.close();
        c.disconnect();
        if (t.total > 0 && t.done < t.total) {
            throw new java.io.IOException("incomplete " + t.done + "/" + t.total);
        }
    }

    // ---- notifications ----

    private void startForegroundWith(Notification n) {
        try {
            if (Build.VERSION.SDK_INT >= 34) {
                // FOREGROUND_SERVICE_TYPE_DATA_SYNC = 1
                startForeground(FG_ID, n, 1);
            } else {
                startForeground(FG_ID, n);
            }
        } catch (Exception ignored) { }
    }

    private Notification.Builder builder() {
        Notification.Builder b = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(this, CHANNEL)
                : new Notification.Builder(this);
        return b.setSmallIcon(android.R.drawable.stat_sys_download)
                .setOngoing(true)
                .setOnlyAlertOnce(true);
    }

    private PendingIntent openLauncherIntent() {
        Intent i = new Intent(this, MainActivity.class);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        return PendingIntent.getActivity(this, 0, i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private Notification summaryNotification() {
        int running = 0;
        synchronized (DownloadService.class) {
            for (Task t : TASKS.values()) if (t.status == ST_RUNNING) running++;
        }
        return builder()
                .setContentTitle("ArtCraft Launcher 下载中")
                .setContentText(running > 0 ? running + " 个软件正在下载" : "下载服务运行中")
                .setContentIntent(openLauncherIntent())
                .build();
    }

    private void updateSummary() {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        nm.notify(FG_ID, summaryNotification());
    }

    private int notifId(Task t) { return 1001 + Math.abs(t.id.hashCode() % 100); }

    private void showProgressNotification(Task t) {
        Intent cancel = new Intent(this, DownloadService.class);
        cancel.setAction(ACTION_CANCEL);
        cancel.putExtra(EXTRA_ID, t.id);
        PendingIntent cancelPi = PendingIntent.getService(this, notifId(t), cancel,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification n = builder()
                .setContentTitle("正在下载 " + t.name)
                .setContentText(t.percent() + "%")
                .setProgress(100, t.percent(), t.total <= 0)
                .setContentIntent(openLauncherIntent())
                .addAction(android.R.drawable.ic_menu_close_clear_cancel, "取消", cancelPi)
                .build();
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        nm.notify(notifId(t), n);
    }

    private void showDoneNotification(Task t) {
        File apk = apkFile(this, t.name);
        Uri uri = Uri.parse("content://com.xiaojie.artcraftlauncher.files/" + apk.getName());
        Intent install = new Intent(Intent.ACTION_VIEW);
        install.setDataAndType(uri, "application/vnd.android.package-archive");
        install.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                | Intent.FLAG_ACTIVITY_NEW_TASK);
        PendingIntent pi = PendingIntent.getActivity(this, notifId(t), install,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification n = builder()
                .setSmallIcon(android.R.drawable.stat_sys_download_done)
                .setOngoing(false)
                .setAutoCancel(true)
                .setContentTitle(t.name + " 下载完成")
                .setContentText("点此安装")
                .setContentIntent(pi)
                .build();
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        nm.notify(notifId(t), n);
    }

    private void showFailedNotification(Task t) {
        Notification n = builder()
                .setOngoing(false)
                .setAutoCancel(true)
                .setContentTitle(t.name + " 下载失败")
                .setContentText("打开 ArtCraft Launcher 重试")
                .setContentIntent(openLauncherIntent())
                .build();
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        nm.notify(notifId(t), n);
    }

    private void cancelNotification(Task t) {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        nm.cancel(notifId(t));
    }

    // ---- lifecycle helpers ----

    private void maybeStop() {
        boolean running = false;
        synchronized (DownloadService.class) {
            for (Task t : TASKS.values()) if (t.status == ST_RUNNING) running = true;
        }
        if (!running) {
            releaseWakeLock();
            stopForeground(true);
            stopSelf();
        } else {
            updateSummary();
        }
    }

    private synchronized void acquireWakeLock() {
        if (wakeLock == null) {
            PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
            wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,
                    "ArtCraftLauncher:download");
            wakeLock.setReferenceCounted(false);
        }
        if (!wakeLock.isHeld()) wakeLock.acquire(4 * 60 * 60 * 1000L);
    }

    private synchronized void releaseWakeLock() {
        if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
    }

    @Override public void onDestroy() {
        releaseWakeLock();
        if (pool != null) pool.shutdownNow();
        super.onDestroy();
    }

    private static void notifyListener() {
        final Listener l = listener;
        if (l != null) MAIN.post(new Runnable() {
            @Override public void run() { l.onDownloadsChanged(); }
        });
    }

    // ---- persistence (survives process death) ----

    private static File stateFile(Context ctx) {
        return new File(ctx.getFilesDir(), "downloads.json");
    }

    private static synchronized void loadPersisted(Context ctx) {
        try {
            File f = stateFile(ctx);
            if (!f.exists()) return;
            InputStream in = new FileInputStream(f);
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            in.close();
            JSONArray arr = new JSONArray(out.toString("UTF-8"));
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.getJSONObject(i);
                Task t = new Task();
                t.id = o.getString("id");
                t.name = o.getString("name");
                t.url = o.getString("url");
                t.total = o.optLong("total", 0);
                t.done = o.optLong("done", 0);
                t.status = o.optInt("status", ST_RUNNING);
                t.versionName = o.optString("versionName", "");
                t.updatedAt = o.optLong("updatedAt", 0);
                if (t.status == ST_DONE && !apkFile(ctx, t.name).exists()) continue;
                if (!TASKS.containsKey(t.id)) TASKS.put(t.id, t);
            }
        } catch (Exception ignored) { }
    }

    private static void persistLocked(Context ctx) {
        try {
            JSONArray arr = new JSONArray();
            for (Task t : TASKS.values()) {
                JSONObject o = new JSONObject();
                o.put("id", t.id);
                o.put("name", t.name);
                o.put("url", t.url);
                o.put("total", t.total);
                o.put("done", t.done);
                o.put("status", t.status);
                o.put("versionName", t.versionName == null ? "" : t.versionName);
                o.put("updatedAt", t.updatedAt);
                arr.put(o);
            }
            FileOutputStream out = new FileOutputStream(stateFile(ctx));
            out.write(arr.toString().getBytes("UTF-8"));
            out.close();
        } catch (Exception ignored) { }
    }
}
