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
    private LinearLayout mainRoot;
    private TextView catalogStatus;
    private TextView downloadsChip;
    private boolean showingDownloads;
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
        LinearLayout chips = new LinearLayout(this);
        chips.setOrientation(LinearLayout.VERTICAL);
        TextView refresh = chip("刷新目录");
        refresh.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { fetchRemoteCatalog(); }
        });
        chips.addView(refresh);
        downloadsChip = chip("下载管理");
        LinearLayout.LayoutParams dcp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        dcp.setMargins(dp(6), dp(6), 0, 0);
        downloadsChip.setLayoutParams(dcp);
        downloadsChip.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { showDownloads(); }
        });
        chips.addView(downloadsChip);
        header.addView(chips);
        root.addView(header);

        ScrollView scroll = new ScrollView(this);
        grid = new LinearLayout(this);
        grid.setOrientation(LinearLayout.VERTICAL);
        grid.setPadding(0, dp(12), 0, dp(6));
        scroll.addView(grid);
        root.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        mainRoot = root;
        setContentView(root);
        updateDownloadsBadge();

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
                        download("launcher", "ArtCraft-Launcher", url, self.optLong("sizeBytes", 0), vn, null, null);
                    }
                });
                grid.addView(banner, 0);
                // Prominent prompt once per new launcher version;
                // the banner above stays until updated.
                final int selfCode = self.optInt("versionCode", 0);
                android.content.SharedPreferences prefs =
                        getSharedPreferences("launcher", MODE_PRIVATE);
                if (prefs.getInt("promptedLauncherCode", 0) < selfCode) {
                    prefs.edit().putInt("promptedLauncherCode", selfCode).apply();
                    new AlertDialog.Builder(this)
                            .setTitle("ArtCraft Launcher 有新版")
                            .setMessage("新版 v" + vn + " 已发布，现在更新吗？"
                                    + "更新后 16 款软件的更新照常自动获取。")
                            .setPositiveButton("立即更新",
                                    new DialogInterface.OnClickListener() {
                                @Override public void onClick(DialogInterface d, int w) {
                                    download("launcher", "ArtCraft-Launcher", url,
                                            self.optLong("sizeBytes", 0), vn,
                                            null, null);
                                }
                            })
                            .setNegativeButton("稍后", null)
                            .show();
                }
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
            @Override public void onDownloadsChanged() {
                updateDownloadsBadge();
                if (showingDownloads) refreshDownloads();
                else refreshDownloadUi();
            }
        });
        updateDownloadsBadge();
        // refresh 打开/更新 states after returning from installer
        if (showingDownloads) refreshDownloads();
        else if (currentCatalog != null) renderCatalog();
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
        String updated = formatUpdatedAt(app.optString("updatedAt", ""));
        if (updated.length() > 0)
            info.addView(singleLine("更新 " + updated, 10, GREY, false));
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
                @Override public void onClick(View v) { download(id, name, url, app.optLong("sizeBytes", 0), versionName, btn, bar); }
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
                @Override public void onClick(View v) { download(id, name, url, app.optLong("sizeBytes", 0), versionName, btn, bar); }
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

    /** Catalog updatedAt (ISO UTC) -> "YYYY-MM-DD" in Asia/Shanghai. */
    private String formatUpdatedAt(String iso) {
        if (iso == null || iso.length() < 10) return "";
        try {
            java.text.SimpleDateFormat in = new java.text.SimpleDateFormat(
                    "yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US);
            in.setTimeZone(java.util.TimeZone.getTimeZone("UTC"));
            java.text.SimpleDateFormat out = new java.text.SimpleDateFormat(
                    "yyyy-MM-dd", Locale.CHINA);
            out.setTimeZone(java.util.TimeZone.getTimeZone("Asia/Shanghai"));
            return out.format(in.parse(iso));
        } catch (Exception e) {
            return iso.substring(0, 10);
        }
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
                          long size, String versionName, Button btn, ProgressBar bar) {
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
        i.putExtra(DownloadService.EXTRA_VERSION, versionName == null ? "" : versionName);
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
            // Priority: a newer catalog version beats an already
            // downloaded older APK — show 更新, not 安装.
            JSONObject catApp = catalogAppById(id);
            int catalogCode = catApp != null ? catApp.optInt("versionCode", 0) : 0;
            int downloadedCode = archiveVersionCode(
                    DownloadService.apkFile(this, name));
            int installedCode = "launcher".equals(id) ? ownVersionCode()
                    : (catApp != null
                            ? installedVersionCode(catApp.optString("package")) : -1);
            if (b != null && catalogCode > installedCode
                    && downloadedCode >= 0 && downloadedCode < catalogCode
                    && catApp != null
                    && catApp.optString("downloadUrl", "").length() > 0) {
                final String newUrl = catApp.optString("downloadUrl", "");
                final long newSize = catApp.optLong("sizeBytes", 0);
                final String newVn = catApp.optString("versionName", "");
                b.setEnabled(true);
                b.setText("更新");
                b.setTextColor(WHITE);
                b.setBackground(rounded(BLACK, BLACK, 999));
                b.setOnClickListener(new View.OnClickListener() {
                    @Override public void onClick(View v) {
                        download(id, name, newUrl, newSize, newVn, b, pb);
                    }
                });
            } else if (b != null && installedCode >= catalogCode
                    && catalogCode > 0 && downloadedCode <= installedCode) {
                b.setEnabled(true);
                b.setText("launcher".equals(id) ? "已最新" : "打开");
                b.setTextColor(WHITE);
                b.setBackground(rounded(BLACK, BLACK, 999));
                b.setOnClickListener(new View.OnClickListener() {
                    @Override public void onClick(View v) {
                        if ("launcher".equals(id)) return;
                        Intent launch = getPackageManager()
                                .getLaunchIntentForPackage(
                                        catApp.optString("package"));
                        if (launch != null) startActivity(launch);
                    }
                });
            } else if (b != null) {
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
            if (autoInstall && downloadedCode >= catalogCode
                    && autoInstalled.add(id + ":" + t.done)) {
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
                        download(id, name, url, total, t.versionName, b, pb);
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
            if (showingDownloads) {
                if (event.getAction() == KeyEvent.ACTION_DOWN) hideDownloads();
                return true;
            }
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


    // ---- 下载管理 (downloads list + package cleanup) ----

    private static class DlEntry {
        String id, name, versionName, state;
        File apk, part;
        long bytes;          // apk + part on disk
        long time;           // download / file time
        int status = -1;     // DownloadService ST_* or -1 orphan
        int percent;
        boolean installed;
        String url; long total;
        String catalogUpdatedAt;
    }

    private LinearLayout downloadsList;
    private TextView downloadsSummary;

    private void updateDownloadsBadge() {
        if (downloadsChip == null) return;
        long bytes = DownloadService.totalPackageBytes(this);
        downloadsChip.setText(bytes > 0 ? "下载管理 · " + fmtSize(bytes) : "下载管理");
    }

    private String fmtSize(long bytes) {
        if (bytes >= 1073741824L)
            return String.format(Locale.US, "%.2f GB", bytes / 1073741824.0);
        if (bytes >= 1048576L)
            return String.format(Locale.US, "%.1f MB", bytes / 1048576.0);
        if (bytes >= 1024L)
            return String.format(Locale.US, "%.0f KB", bytes / 1024.0);
        return bytes + " B";
    }

    private void showDownloads() {
        showingDownloads = true;
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BG);
        root.setPadding(dp(18), dp(14), dp(18), dp(10));

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        TextView back = chip("‹ 返回");
        back.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { hideDownloads(); }
        });
        header.addView(back);
        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        titles.setPadding(dp(12), 0, 0, 0);
        titles.addView(text("下载管理", 22, BLACK, true));
        downloadsSummary = text("", 12, GREY, false);
        titles.addView(downloadsSummary);
        header.addView(titles, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        root.addView(header);

        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setPadding(0, dp(12), 0, dp(4));
        TextView cleanAll = chip("清理全部安装包");
        cleanAll.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { confirmClean(false); }
        });
        actions.addView(cleanAll);
        TextView cleanInstalled = chip("清理已安装的包");
        cleanInstalled.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { confirmClean(true); }
        });
        actions.addView(cleanInstalled);
        root.addView(actions);

        ScrollView scroll = new ScrollView(this);
        downloadsList = new LinearLayout(this);
        downloadsList.setOrientation(LinearLayout.VERTICAL);
        downloadsList.setPadding(0, dp(8), 0, dp(6));
        scroll.addView(downloadsList);
        root.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        setContentView(root);
        refreshDownloads();
    }

    private void hideDownloads() {
        showingDownloads = false;
        setContentView(mainRoot);
        updateDownloadsBadge();
        if (currentCatalog != null) renderCatalog();
    }

    private JSONObject catalogAppByName(String name) {
        try {
            JSONArray apps = currentCatalog.getJSONArray("apps");
            for (int i = 0; i < apps.length(); i++) {
                JSONObject a = apps.getJSONObject(i);
                if (name.equals(a.optString("name"))) return a;
            }
        } catch (Exception ignored) { }
        return null;
    }

    private JSONObject catalogAppById(String id) {
        try {
            if ("launcher".equals(id)) return currentCatalog.optJSONObject("launcher");
            JSONArray apps = currentCatalog.getJSONArray("apps");
            for (int i = 0; i < apps.length(); i++) {
                JSONObject a = apps.getJSONObject(i);
                if (id.equals(a.optString("id"))) return a;
            }
        } catch (Exception ignored) { }
        return null;
    }

    /** versionCode inside a downloaded APK file, -1 if unreadable. */
    private int archiveVersionCode(File apk) {
        try {
            if (apk == null || !apk.exists()) return -1;
            android.content.pm.PackageInfo pi = getPackageManager()
                    .getPackageArchiveInfo(apk.getAbsolutePath(), 0);
            return pi == null ? -1 : (int) pi.getLongVersionCode();
        } catch (Exception e) { return -1; }
    }

    /** Tasks from downloads.json merged with a scan of the download dir,
     *  so orphan .apk/.part files are listed and cleanable too. */
    private java.util.List<DlEntry> collectDownloads() {
        java.util.Map<String, DlEntry> byName = new java.util.LinkedHashMap<>();
        for (DownloadService.Task t : DownloadService.snapshot(this)) {
            DlEntry e = new DlEntry();
            e.id = t.id; e.name = t.name; e.versionName = t.versionName;
            e.status = t.status; e.percent = t.percent();
            e.url = t.url; e.total = t.total; e.time = t.updatedAt;
            e.apk = DownloadService.apkFile(this, t.name);
            e.part = new File(e.apk.getAbsolutePath() + ".part");
            byName.put(t.name, e);
        }
        File[] files = DownloadService.downloadDir(this).listFiles();
        if (files != null) for (File f : files) {
            String fn = f.getName();
            String name = null;
            if (fn.endsWith("-zh50.apk")) name = fn.substring(0, fn.length() - 9);
            else if (fn.endsWith("-zh50.apk.part")) name = fn.substring(0, fn.length() - 14);
            else if (fn.endsWith(".apk")) name = fn.substring(0, fn.length() - 4);
            else if (fn.endsWith(".apk.part")) name = fn.substring(0, fn.length() - 9);
            if (name == null || name.length() == 0) continue;
            DlEntry e = byName.get(name);
            if (e == null) {
                e = new DlEntry();
                e.name = name;
                e.apk = new File(DownloadService.downloadDir(this), name + "-zh50.apk");
                if (!e.apk.exists() && fn.endsWith(".apk")) e.apk = f;
                e.part = new File(e.apk.getAbsolutePath() + ".part");
                byName.put(name, e);
            }
        }
        java.util.List<DlEntry> out = new java.util.ArrayList<>();
        for (DlEntry e : byName.values()) {
            long apkLen = e.apk.exists() ? e.apk.length() : 0;
            long partLen = e.part.exists() ? e.part.length() : 0;
            e.bytes = apkLen + partLen;
            if (e.status != DownloadService.ST_RUNNING && e.bytes == 0) {
                if (e.id != null) DownloadService.removeTask(this, e.id);
                continue; // stale record, file already gone
            }
            if (e.time <= 0) e.time = Math.max(e.apk.lastModified(), e.part.lastModified());
            JSONObject app = catalogAppByName(e.name);
            if (e.id == null) e.id = app != null ? app.optString("id")
                    : ("ArtCraft-Launcher".equals(e.name) ? "launcher" : e.name);
            if (e.versionName == null || e.versionName.length() == 0)
                e.versionName = app != null ? app.optString("versionName", "") : "";
            if (app != null) e.catalogUpdatedAt = app.optString("updatedAt", "");
            else if ("launcher".equals(e.id) && currentCatalog != null) {
                JSONObject self = currentCatalog.optJSONObject("launcher");
                if (self != null) e.catalogUpdatedAt = self.optString("updatedAt", "");
            }
            int installedCode = -1, catalogCode = 0;
            if ("launcher".equals(e.id)) {
                installedCode = ownVersionCode();
                JSONObject self = currentCatalog != null
                        ? currentCatalog.optJSONObject("launcher") : null;
                if (self != null) catalogCode = self.optInt("versionCode", 0);
            } else if (app != null) {
                installedCode = installedVersionCode(app.optString("package"));
                catalogCode = app.optInt("versionCode", 0);
            }
            e.installed = installedCode >= 0 && catalogCode > 0
                    && installedCode >= catalogCode;
            if (e.status == DownloadService.ST_RUNNING)
                e.state = "下载中 " + e.percent + "%";
            else if (e.status == DownloadService.ST_FAILED)
                e.state = "下载失败";
            else if (apkLen > 0) {
                int downloadedCode = archiveVersionCode(e.apk);
                if (e.installed) e.state = "已安装";
                else if (catalogCode > 0 && downloadedCode >= 0
                        && downloadedCode < catalogCode)
                    e.state = "已过时 · 有新版";
                else e.state = "已下载";
            }
            else
                e.state = "未完成";
            out.add(e);
        }
        java.util.Collections.sort(out, new java.util.Comparator<DlEntry>() {
            @Override public int compare(DlEntry a, DlEntry b) {
                return Long.compare(b.time, a.time);
            }
        });
        return out;
    }

    private void refreshDownloads() {
        if (downloadsList == null) return;
        java.util.List<DlEntry> entries = collectDownloads();
        long total = 0;
        for (DlEntry e : entries) total += e.bytes;
        downloadsSummary.setText(entries.isEmpty()
                ? "暂无下载的安装包"
                : entries.size() + " 个安装包 · 共 " + fmtSize(total));
        downloadsList.removeAllViews();
        if (entries.isEmpty()) {
            TextView empty = text("还没有下载任何软件，下载后安装包会列在这里，可随时清理。",
                    13, GREY, false);
            empty.setPadding(dp(4), dp(16), dp(4), 0);
            downloadsList.addView(empty);
            return;
        }
        for (DlEntry e : entries) downloadsList.addView(downloadRow(e));
    }

    private View downloadRow(final DlEntry e) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.HORIZONTAL);
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setPadding(dp(10), dp(10), dp(10), dp(10));
        card.setBackground(rounded(WHITE, LINE, 16));
        LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cp.setMargins(dp(2), dp(4), dp(2), dp(4));
        card.setLayoutParams(cp);

        ImageView icon = new ImageView(this);
        try {
            String path = "launcher".equals(e.id) ? "logo.png" : "icons/" + e.id + ".png";
            InputStream in = getAssets().open(path);
            icon.setImageBitmap(BitmapFactory.decodeStream(in));
            in.close();
        } catch (Exception ignored) { }
        icon.setScaleType(ImageView.ScaleType.FIT_CENTER);
        card.addView(icon, new LinearLayout.LayoutParams(dp(42), dp(42)));

        LinearLayout info = new LinearLayout(this);
        info.setOrientation(LinearLayout.VERTICAL);
        info.setPadding(dp(9), 0, dp(4), 0);
        info.addView(singleLine(e.name, 14, BLACK, true));
        String when = e.time > 0 ? new java.text.SimpleDateFormat("MM-dd HH:mm",
                Locale.CHINA).format(new java.util.Date(e.time)) : "";
        info.addView(singleLine(e.state
                + (e.versionName != null && e.versionName.length() > 0
                        ? " · v" + e.versionName : "")
                + " · " + fmtSize(e.bytes)
                + (when.length() > 0 ? " · " + when : ""), 11, GREY, false));
        String upd = formatUpdatedAt(e.catalogUpdatedAt);
        if (upd.length() > 0)
            info.addView(singleLine("更新 " + upd, 10, GREY, false));
        if (e.status == DownloadService.ST_RUNNING) {
            ProgressBar bar = new ProgressBar(this, null,
                    android.R.attr.progressBarStyleHorizontal);
            bar.setMax(100);
            bar.setProgress(e.percent);
            LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, dp(4));
            blp.setMargins(0, dp(5), dp(6), 0);
            info.addView(bar, blp);
        }
        card.addView(info, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        if (e.status == DownloadService.ST_RUNNING) {
            card.addView(rowButton("取消", new View.OnClickListener() {
                @Override public void onClick(View v) {
                    Intent i = new Intent(MainActivity.this, DownloadService.class);
                    i.setAction(DownloadService.ACTION_CANCEL);
                    i.putExtra(DownloadService.EXTRA_ID, e.id);
                    startService(i);
                    handler.postDelayed(new Runnable() {
                        @Override public void run() { refreshDownloads(); }
                    }, 400);
                }
            }));
        } else {
            if (e.apk.exists() && e.apk.length() > 0) {
                card.addView(rowButton("安装", new View.OnClickListener() {
                    @Override public void onClick(View v) { installApk(e.apk); }
                }));
            } else if (e.status == DownloadService.ST_FAILED && e.url != null) {
                card.addView(rowButton("重试", new View.OnClickListener() {
                    @Override public void onClick(View v) {
                        download(e.id, e.name, e.url, e.total, e.versionName, null, null);
                        handler.postDelayed(new Runnable() {
                            @Override public void run() { refreshDownloads(); }
                        }, 400);
                    }
                }));
            }
            card.addView(rowButton("删除", new View.OnClickListener() {
                @Override public void onClick(View v) { confirmDelete(e); }
            }));
        }
        return card;
    }

    private Button rowButton(String label, View.OnClickListener listener) {
        Button b = new Button(this);
        b.setText(label);
        b.setTextSize(12);
        b.setTextColor(WHITE);
        b.setBackground(rounded(BLACK, BLACK, 999));
        b.setPadding(dp(12), dp(4), dp(12), dp(4));
        b.setMinWidth(0); b.setMinimumWidth(0);
        b.setMinHeight(0); b.setMinimumHeight(0);
        b.setSingleLine(true);
        b.setOnClickListener(listener);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(34));
        lp.setMargins(dp(6), 0, 0, 0);
        b.setLayoutParams(lp);
        return b;
    }

    private long deleteEntry(DlEntry e) {
        long freed = 0;
        if (e.apk.exists()) { freed += e.apk.length(); e.apk.delete(); }
        if (e.part.exists()) { freed += e.part.length(); e.part.delete(); }
        if (e.id != null) DownloadService.removeTask(this, e.id);
        return freed;
    }

    private void confirmDelete(final DlEntry e) {
        new AlertDialog.Builder(this)
                .setTitle("删除 " + e.name + " 安装包？")
                .setMessage("将释放 " + fmtSize(e.bytes) + "，已安装的软件不受影响。")
                .setPositiveButton("删除", new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int w) {
                        long freed = deleteEntry(e);
                        Toast.makeText(MainActivity.this,
                                "已删除，释放 " + fmtSize(freed), Toast.LENGTH_SHORT).show();
                        updateDownloadsBadge();
                        refreshDownloads();
                    }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    private void confirmClean(final boolean installedOnly) {
        java.util.List<DlEntry> targets = new java.util.ArrayList<>();
        long total = 0;
        for (DlEntry e : collectDownloads()) {
            if (e.status == DownloadService.ST_RUNNING) continue;
            if (installedOnly && !e.installed) continue;
            targets.add(e);
            total += e.bytes;
        }
        if (targets.isEmpty()) {
            Toast.makeText(this, installedOnly ? "没有已安装软件的安装包可清理"
                    : "没有可清理的安装包", Toast.LENGTH_SHORT).show();
            return;
        }
        final java.util.List<DlEntry> list = targets;
        new AlertDialog.Builder(this)
                .setTitle(installedOnly ? "清理已安装的安装包？" : "清理全部安装包？")
                .setMessage("共 " + list.size() + " 个，将释放 " + fmtSize(total)
                        + "。已安装的软件不受影响，正在下载的不会清理。")
                .setPositiveButton("清理", new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int w) {
                        long freed = 0;
                        for (DlEntry e : list) freed += deleteEntry(e);
                        Toast.makeText(MainActivity.this,
                                "已清理，释放 " + fmtSize(freed), Toast.LENGTH_SHORT).show();
                        updateDownloadsBadge();
                        refreshDownloads();
                    }
                })
                .setNegativeButton("取消", null)
                .show();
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
