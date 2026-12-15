package com.xiaojie.artcraftlauncher;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.InputStream;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/**
 * ArtCraft Launcher 平台: lists the full 16-app suite from a bundled catalog,
 * downloads the encapsulated (zh50) APKs and hands them to the system installer.
 * Rules: sensor landscape, Chinese UI, compact (50%-style) layout, no text input
 * so the virtual keyboard never appears, back requires exit confirmation.
 */
public class MainActivity extends Activity {
    private final Map<Long, String> pendingDownloads = new HashMap<>();
    private BroadcastReceiver downloadReceiver;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        Locale.setDefault(Locale.SIMPLIFIED_CHINESE);
        super.onCreate(savedInstanceState);
        getWindow().setSoftInputMode(0x33); // stateAlwaysHidden | adjustNothing

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.rgb(18, 18, 22));
        root.setPadding(dp(16), dp(12), dp(16), dp(12));

        TextView title = text("ArtCraft Launcher", 20, Color.WHITE, true);
        root.addView(title);
        TextView sub = text("全套 16 款 · 横屏 · 中文 · 界面50% · 无虚拟键盘 · 返回二次确认", 12, Color.rgb(170, 170, 180), false);
        root.addView(sub);

        ScrollView scroll = new ScrollView(this);
        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(list);
        root.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        setContentView(root);

        try {
            JSONObject catalog = new JSONObject(readAsset("catalog.json"));
            JSONArray apps = catalog.getJSONArray("apps");
            for (int i = 0; i < apps.length(); i++) {
                list.addView(appRow(apps.getJSONObject(i)));
            }
        } catch (Exception e) {
            list.addView(text("目录读取失败：" + e.getMessage(), 13, Color.RED, false));
        }

        downloadReceiver = new BroadcastReceiver() {
            @Override public void onReceive(Context ctx, Intent intent) {
                long id = intent.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1);
                String file = pendingDownloads.remove(id);
                if (file != null) installApk(new File(file));
            }
        };
        IntentFilter filter = new IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE);
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(downloadReceiver, filter, Context.RECEIVER_EXPORTED);
        } else {
            registerReceiver(downloadReceiver, filter);
        }
    }

    @Override
    protected void onDestroy() {
        if (downloadReceiver != null) unregisterReceiver(downloadReceiver);
        super.onDestroy();
    }

    private View appRow(final JSONObject app) throws Exception {
        final String name = app.getString("name");
        final String pkg = app.getString("package");
        final String url = app.optString("download_url", "");
        final String status = app.optString("status", "");

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(10), dp(8), dp(10), dp(8));
        row.setBackgroundColor(Color.rgb(30, 30, 38));
        LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rp.setMargins(0, dp(4), 0, dp(4));
        row.setLayoutParams(rp);

        LinearLayout info = new LinearLayout(this);
        info.setOrientation(LinearLayout.VERTICAL);
        info.addView(text(name + "  " + app.getString("version"), 15, Color.WHITE, true));
        info.addView(text(app.getDouble("size_mb") + " MB · " + status, 11, Color.rgb(160, 160, 170), false));
        row.addView(info, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        final boolean installed = isInstalled(pkg);
        Button btn = new Button(this);
        btn.setTextSize(13);
        if (installed) {
            btn.setText("打开");
            btn.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) {
                    Intent launch = getPackageManager().getLaunchIntentForPackage(pkg);
                    if (launch != null) startActivity(launch);
                    else Toast.makeText(MainActivity.this, "无法打开 " + name, Toast.LENGTH_SHORT).show();
                }
            });
        } else if (url.length() > 0) {
            btn.setText("下载");
            btn.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) { download(name, url); }
            });
        } else {
            btn.setText("待发布");
            btn.setEnabled(false);
        }
        row.addView(btn);
        return row;
    }

    private void download(String name, String url) {
        try {
            File dir = new File(getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS), "ArtCraft");
            if (!dir.exists()) dir.mkdirs();
            File out = new File(dir, name + "-zh50.apk");
            DownloadManager dm = (DownloadManager) getSystemService(DOWNLOAD_SERVICE);
            DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url));
            req.setTitle(name + "（中文50%封装版）");
            req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            req.setDestinationUri(Uri.fromFile(out));
            long id = dm.enqueue(req);
            pendingDownloads.put(id, out.getAbsolutePath());
            Toast.makeText(this, "开始下载 " + name, Toast.LENGTH_SHORT).show();
        } catch (Exception e) {
            Toast.makeText(this, "下载失败：" + e.getMessage(), Toast.LENGTH_LONG).show();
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
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        startActivity(intent);
    }

    private boolean isInstalled(String pkg) {
        try {
            getPackageManager().getPackageInfo(pkg, 0);
            return true;
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        }
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (event.getKeyCode() == KeyEvent.KEYCODE_BACK) {
            if (event.getAction() == KeyEvent.ACTION_DOWN) {
                new AlertDialog.Builder(this)
                        .setTitle("退出 ArtCraft Launcher？")
                        .setMessage("确定要退出吗？")
                        .setPositiveButton("退出", new android.content.DialogInterface.OnClickListener() {
                            @Override public void onClick(android.content.DialogInterface d, int w) { finish(); }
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
        if (bold) t.setTypeface(t.getTypeface(), android.graphics.Typeface.BOLD);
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
