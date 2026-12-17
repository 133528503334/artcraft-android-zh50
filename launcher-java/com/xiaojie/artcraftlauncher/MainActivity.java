package com.xiaojie.artcraftlauncher;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.ProgressBar;
import android.os.Handler;
import android.os.Looper;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/**
 * ArtCraft Launcher: black-and-white flat UI, landscape, Chinese,
 * portrait, no text input (virtual keyboard never appears), back requires
 * exit confirmation. Lists the 16-app suite, downloads the zh50
 * APKs from the user's GitHub Release and hands them to the
 * system installer; installed apps show 打开.
 */
public class MainActivity extends Activity {
    // Remote catalog: app updates are published to the zh50-latest Release
    // + catalog.json on main; the launcher fetches it on start / refresh,
    // so updating an app never requires reinstalling the launcher.
    private static final String CATALOG_URL =
            "https://raw.githubusercontent.com/133528503334/artcraft-android-zh50/main/catalog.json";
    private LinearLayout grid;
    private TextView catalogStatus;
    private JSONObject currentCatalog;
    private static final int BLACK = Color.rgb(10, 10, 10);
    private static final int WHITE = Color.WHITE;
    private static final int GREY = Color.rgb(110, 110, 110);
    private static final int LINE = Color.rgb(225, 225, 225);
    private static final int BG = Color.rgb(250, 249, 246);

    private final Map<String, Button> downloadButtons = new HashMap<>();
    private final Map<String, ProgressBar> downloadBars = new HashMap<>();
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final java.util.Set<String> autoInstalled = new java.util.HashSet<>();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        Locale.setDefault(Locale.SIMPLIFIED_CHINESE);
        super.onCreate(savedInstanceState);
        getWindow().setSoftInputMode(0x33); // stateAlwaysHidden | adjustNothing

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BG);
        root.setPadding(dp(18), dp(14), dp(18), dp(10));

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        ImageView logo = new ImageView(this);
        try {
            InputStream in = getAssets().open("logo.png");
            logo.setImageBitmap(BitmapFactory.decodeStream(in));
            in.close();
        } catch (Exception ignored) { }
        header.addView(logo, new LinearLayout.LayoutParams(dp(52), dp(52)));

        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        titles.setPadding(dp(12), 0, 0, 0);
        titles.addView(text("ArtCraft Launcher", 24, BLACK, true));
        titles.addView(text("全套 16 款 · 中文 · 自动获取更新", 12, GREY, false));
        catalogStatus = text("目录：本地", 11, GREY, false);
        titles.addView(catalogStatus);
        header.addView(titles, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView refresh = chip("刷新目录");
        refresh.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { fetchRemoteCatalog(); }
        });
        header.addView(refresh);
        root.addView(header);

        ScrollView scroll = new ScrollView(this);
        grid = new LinearLayout(this);
        grid.setOrientation(LinearLayout.VERTICAL);
        grid.setPadding(0, dp(12), 0, dp(6));
        scroll.addView(grid);
        root.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        setContentView(root);

        try {
            String cached = readCache();
            currentCatalog = new JSONObject(cached != null ? cached : readAsset("catalog.json"));
            catalogStatus.setText(cached != null ? "目录：缓存（正在检查更新…）" : "目录：本地（正在检查更新…）");
            renderCatalog();
        } catch (Exception e) {
            grid.addView(text("目录读取失败：" + e.getMessage(), 13, Color.RED, false));
        }
        fetchRemoteCatalog();

        // resume any download left incomplete (background / process death)
        startService(new Intent(this, DownloadService.class));
    }


    private void renderCatalog() {
        grid.removeAllViews();
        try {
            JSONArray apps = currentCatalog.getJSONArray("apps");
            LinearLayout row = null;
            for (int i = 0; i < apps.length(); i++) {
                if (i % 2 == 0) {
                    row = new LinearLayout(this);
                    row.setOrientation(LinearLayout.HORIZONTAL);
                    grid.addView(row);
                }
                row.addView(appCard(apps.getJSONObject(i)),
                        new LinearLayout.LayoutParams(0,
                                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
            }
            JSONObject self = currentCatalog.optJSONObject("launcher");
            if (self != null && self.optInt("versionCode", 0) > ownVersionCode()
                    && self.optString("downloadUrl", "").length() > 0) {
                final String url = self.getString("downloadUrl");
                final String vn = self.optString("versionName", "");
                TextView banner = text("ArtCraft Launcher 有新版 v" + vn + "，点此更新", 13, WHITE, true);
                banner.setGravity(Gravity.CENTER);
                banner.setPadding(dp(12), dp(8), dp(12), dp(8));
                banner.setBackground(rounded(BLACK, BLACK, 12));
                banner.setOnClickListener(new View.OnClickListener() {
                    @Override public void onClick(View v) {
                        download("launcher", "ArtCraft-Launcher", url, self.optLong("sizeBytes", 0), null, null);
                    }
                });
                grid.addView(banner, 0);
            }
        } catch (Exception e) {
            grid.addView(text("目录读取失败：" + e.getMessage(), 13, Color.RED, false));
        }
    }

    private int ownVersionCode() {
        try {
            return (int) getPackageManager().getPackageInfo(getPackageName(), 0)
                    .getLongVersionCode();
        } catch (Exception e) { return 0; }
    }

    private void fetchRemoteCatalog() {
        catalogStatus.setText("目录：正在检查更新…");
        new Thread(new Runnable() {
            @Override public void run() {
                String body = null;
                try {
                    HttpURLConnection c = (HttpURLConnection) new URL(
                            CATALOG_URL + "?t=" + System.currentTimeMillis()).openConnection();
                    c.setConnectTimeout(8000);
                    c.setReadTimeout(8000);
                    c.setRequestProperty("Cache-Control", "no-cache");
                    if (c.getResponseCode() == 200) {
                        InputStream in = c.getInputStream();
                        ByteArrayOutputStream out = new ByteArrayOutputStream();
                        byte[] buf = new byte[8192];
                        int n;
                        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                        in.close();
                        body = out.toString("UTF-8");
                        new JSONObject(body).getJSONArray("apps"); // validate
                    }
                    c.disconnect();
                } catch (Exception ignored) { body = null; }
                final String result = body;
                handler.post(new Runnable() {
                    @Override public void run() {
                        if (result != null) {
                            try {
                                currentCatalog = new JSONObject(result);
                                writeCache(result);
                                renderCatalog();
                                catalogStatus.setText("目录：已更新（远程）");
                            } catch (Exception e) {
                                catalogStatus.setText("目录：远程数据异常，用本地");
                            }
                        } else {
                            catalogStatus.setText("目录：离线，用缓存/本地");
                        }
                    }
                });
            }
        }).start();
    }

    private File cacheFile() { return new File(getFilesDir(), "catalog-cache.json"); }

    private String readCache() {
        try {
            File f = cacheFile();
            if (!f.exists()) return null;
            InputStream in = new FileInputStream(f);
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            in.close();
            String s = out.toString("UTF-8");
            new JSONObject(s).getJSONArray("apps");
            return s;
        } catch (Exception e) { return null; }
    }

    private void writeCache(String body) {
        try {
            FileOutputStream out = new FileOutputStream(cacheFile());
            out.write(body.getBytes("UTF-8"));
            out.close();
        } catch (Exception ignored) { }
    }

    @Override
    protected void onResume() {
        super.onResume();
        DownloadService.setListener(new DownloadService.Listener() {
            @Override public void onDownloadsChanged() { refreshDownloadUi(); }
        });
        // refresh 打开/更新 states after returning from installer
        if (currentCatalog != null) renderCatalog();
    }

    @Override
    protected void onPause() {
        // downloads keep running in DownloadService; only detach UI updates
        DownloadService.setListener(null);
        super.onPause();
    }

    private View appCard(final JSONObject app) throws Exception {
        final String id = app.getString("id");
        final String name = app.getString("name");
        final String pkg = app.getString("package");
        final String url = app.has("downloadUrl") ? app.optString("downloadUrl", "")
                : app.optString("download_url", "");
        final String status = app.optString("status", "");
        final boolean published = "published".equals(status) || "已发布".equals(status);
        final int catalogCode = app.optInt("versionCode", 0);
        final String versionName = app.has("versionName")
                ? app.optString("versionName", "") : app.optString("version", "");
        final double sizeMb = app.has("sizeBytes")
                ? app.optLong("sizeBytes", 0) / 1048576.0 : app.optDouble("size_mb", 0);

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.HORIZONTAL);
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setPadding(dp(10), dp(10), dp(10), dp(10));
        card.setBackground(rounded(WHITE, LINE, 16));
        LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cp.setMargins(dp(4), dp(4), dp(4), dp(4));
        card.setLayoutParams(cp);

        ImageView icon = new ImageView(this);
        try {
            InputStream in = getAssets().open("icons/" + id + ".png");
            icon.setImageBitmap(BitmapFactory.decodeStream(in));
            in.close();
        } catch (Exception ignored) { }
        icon.setScaleType(ImageView.ScaleType.FIT_CENTER);
        card.addView(icon, new LinearLayout.LayoutParams(dp(42), dp(42)));

        LinearLayout info = new LinearLayout(this);
        info.setOrientation(LinearLayout.VERTICAL);
        info.setPadding(dp(9), 0, dp(4), 0);
        info.addView(singleLine(name, 13, BLACK, true));
        info.addView(singleLine(app.optString("desc", ""), 11, GREY, false));
        info.addView(singleLine("v" + versionName + " · "
                + String.format(Locale.US, "%.1f", sizeMb) + " MB", 10, GREY, false));
        final ProgressBar bar = new ProgressBar(this, null,
                android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);
        bar.setProgress(0);
        bar.setVisibility(View.GONE);
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(4));
        blp.setMargins(0, dp(5), dp(6), 0);
        info.addView(bar, blp);
        card.addView(info, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        Button btn = new Button(this);
        btn.setTextSize(12);
        btn.setPadding(dp(12), dp(4), dp(12), dp(4));
        btn.setMinWidth(0);
        btn.setMinimumWidth(0);
        btn.setMinHeight(0);
        btn.setMinimumHeight(0);
        btn.setSingleLine(true);
        int installedCode = installedVersionCode(pkg);
        if (installedCode >= 0 && catalogCode > installedCode && published
                && url.length() > 0) {
            btn.setText("更新");
            btn.setTextColor(WHITE);
            btn.setBackground(rounded(BLACK, BLACK, 999));
            btn.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) { download(id, name, url, app.optLong("sizeBytes", 0), btn, bar); }
            });
        } else if (installedCode >= 0) {
            btn.setText("打开");
            btn.setTextColor(WHITE);
            btn.setBackground(rounded(BLACK, BLACK, 999));
            btn.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) {
                    Intent launch = getPackageManager().getLaunchIntentForPackage(pkg);
                    if (launch != null) startActivity(launch);
                    else Toast.makeText(MainActivity.this, "无法打开 " + name,
                            Toast.LENGTH_SHORT).show();
                }
            });
        } else if (url.length() > 0 && published) {
            btn.setText("下载");
            btn.setTextColor(WHITE);
            btn.setBackground(rounded(BLACK, BLACK, 999));
            btn.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) { download(id, name, url, app.optLong("sizeBytes", 0), btn, bar); }
            });
        } else {
            btn.setText("待发布");
            btn.setTextColor(GREY);
            btn.setBackground(rounded(Color.rgb(240, 240, 240), LINE, 999));
            btn.setEnabled(false);
        }
        card.addView(btn, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(34)));
        downloadButtons.put(id, btn);
        downloadBars.put(id, bar);
        applyDownloadState(id, name, false);
        return card;
    }

    private TextView singleLine(String s, int sp, int color, boolean bold) {
        TextView t = text(s, sp, color, bold);
        t.setSingleLine(true);
        t.setEllipsize(android.text.TextUtils.TruncateAt.END);
        return t;
    }

    private TextView chip(String s) {
        TextView t = text(s, 11, WHITE, true);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(12), dp(5), dp(12), dp(5));
        t.setBackground(rounded(BLACK, BLACK, 999));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.setMargins(dp(6), 0, 0, 0);
        t.setLayoutParams(lp);
        return t;
    }

    private GradientDrawable rounded(int fill, int stroke, int radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(dp(radiusDp));
        d.setStroke(dp(1), stroke);
        return d;
    }

    private void download(final String id, final String name, final String url,
                          long size, Button btn, ProgressBar bar) {
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission("android.permission.POST_NOTIFICATIONS")
                        != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 1);
        }
        if (btn != null) downloadButtons.put(id, btn);
        if (bar != null) downloadBars.put(id, bar);
        Intent i = new Intent(this, DownloadService.class);
        i.setAction(DownloadService.ACTION_START);
        i.putExtra(DownloadService.EXTRA_ID, id);
        i.putExtra(DownloadService.EXTRA_NAME, name);
        i.putExtra(DownloadService.EXTRA_URL, url);
        i.putExtra(DownloadService.EXTRA_SIZE, size);
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(i);
        else startService(i);
        Toast.makeText(this, "开始下载 " + name + "（后台继续下载）",
                Toast.LENGTH_SHORT).show();
        handler.postDelayed(new Runnable() {
            @Override public void run() { refreshDownloadUi(); }
        }, 300);
    }

    private void refreshDownloadUi() {
        for (DownloadService.Task t : DownloadService.snapshot(this)) {
            applyDownloadState(t.id, t.name, true);
        }
    }

    private void applyDownloadState(final String id, final String name, boolean autoInstall) {
        DownloadService.Task t = DownloadService.task(this, id);
        if (t == null) return;
        Button b = downloadButtons.get(id);
        ProgressBar pb = downloadBars.get(id);
        if (t.status == DownloadService.ST_RUNNING) {
            if (pb != null) {
                pb.setVisibility(View.VISIBLE);
                pb.setProgress(t.percent());
            }
            if (b != null) {
                b.setEnabled(true);
                b.setText("下载中 " + t.percent() + "%");
                b.setTextColor(WHITE);
                b.setBackground(rounded(BLACK, BLACK, 999));
                b.setOnClickListener(new View.OnClickListener() {
                    @Override public void onClick(View v) {
                        new AlertDialog.Builder(MainActivity.this)
                                .setTitle("取消下载 " + name + "？")
                                .setMessage("切到后台不会中断下载，只有取消才会停止。")
                                .setPositiveButton("取消下载",
                                        new DialogInterface.OnClickListener() {
                                    @Override public void onClick(DialogInterface d, int w) {
                                        Intent i = new Intent(MainActivity.this,
                                                DownloadService.class);
                                        i.setAction(DownloadService.ACTION_CANCEL);
                                        i.putExtra(DownloadService.EXTRA_ID, id);
                                        startService(i);
                                        handler.postDelayed(new Runnable() {
                                            @Override public void run() {
                                                if (currentCatalog != null) renderCatalog();
                                            }
                                        }, 400);
                                    }
                                })
                                .setNegativeButton("继续下载", null)
                                .show();
                    }
                });
            }
        } else if (t.status == DownloadService.ST_DONE) {
            if (pb != null) pb.setVisibility(View.GONE);
            if (b != null) {
                b.setEnabled(true);
                b.setText("安装");
                b.setTextColor(WHITE);
                b.setBackground(rounded(BLACK, BLACK, 999));
                b.setOnClickListener(new View.OnClickListener() {
                    @Override public void onClick(View v) {
                        installApk(DownloadService.apkFile(MainActivity.this, name));
                    }
                });
            }
            if (autoInstall && autoInstalled.add(id + ":" + t.done)) {
                installApk(DownloadService.apkFile(this, name));
            }
        } else if (t.status == DownloadService.ST_FAILED) {
            if (pb != null) pb.setVisibility(View.GONE);
            if (b != null) {
                b.setEnabled(true);
                b.setText("失败重试");
                final String url = t.url;
                final long total = t.total;
                b.setOnClickListener(new View.OnClickListener() {
                    @Override public void onClick(View v) {
                        download(id, name, url, total, b, pb);
                    }
                });
            }
        }
    }

    private void installApk(File apk) {
        if (!apk.exists()) {
            Toast.makeText(this, "下载文件不存在", Toast.LENGTH_LONG).show();
            return;
        }
        Uri uri = Uri.parse("content://com.xiaojie.artcraftlauncher.files/" + apk.getName());
        Intent intent = new Intent(Intent.ACTION_VIEW);
        intent.setDataAndType(uri, "application/vnd.android.package-archive");
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                | Intent.FLAG_ACTIVITY_NEW_TASK);
        startActivity(intent);
    }

    private int installedVersionCode(String pkg) {
        try {
            return (int) getPackageManager().getPackageInfo(pkg, 0).getLongVersionCode();
        } catch (PackageManager.NameNotFoundException e) {
            return -1;
        }
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (event.getKeyCode() == KeyEvent.KEYCODE_BACK) {
            if (event.getAction() == KeyEvent.ACTION_DOWN) {
                new AlertDialog.Builder(this)
                        .setTitle("退出 ArtCraft Launcher？")
                        .setMessage("确定要退出吗？")
                        .setPositiveButton("退出", new DialogInterface.OnClickListener() {
                            @Override public void onClick(DialogInterface d, int w) { finish(); }
                        })
                        .setNegativeButton("取消", null)
                        .show();
            }
            return true;
        }
        return super.dispatchKeyEvent(event);
    }

    private TextView text(String s, int sp, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(color);
        if (bold) t.setTypeface(t.getTypeface(), Typeface.BOLD);
        return t;
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density + 0.5f);
    }

    private String readAsset(String name) throws Exception {
        InputStream in = getAssets().open(name);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        in.close();
        return out.toString("UTF-8");
    }
}
