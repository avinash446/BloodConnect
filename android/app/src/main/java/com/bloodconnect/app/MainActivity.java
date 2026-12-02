package com.bloodconnect.app;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.JsResult;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.TextView;

import androidx.swiperefreshlayout.widget.SwipeRefreshLayout;

public class MainActivity extends Activity {

    private static final String OFFLINE_URL = "file:///android_asset/offline.html";

    private WebView web;
    private SwipeRefreshLayout swipe;
    private View splash;
    private TextView splashMsg;
    private String appHost;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable slowHint = new Runnable() {
        @Override public void run() { splashMsg.setText(R.string.loading_slow); }
    };

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        web = findViewById(R.id.web);
        swipe = findViewById(R.id.swipe);
        splash = findViewById(R.id.splash);
        splashMsg = findViewById(R.id.splash_msg);
        appHost = Uri.parse(BuildConfig.APP_URL).getHost();

        // dark icons on the white navigation bar
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            View decor = getWindow().getDecorView();
            decor.setSystemUiVisibility(decor.getSystemUiVisibility() | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        }

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setTextZoom(100);
        s.setAllowFileAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setUserAgentString(s.getUserAgentString() + " BloodConnectApp/1.0");
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        web.setBackgroundColor(0xFFF5F6F9);

        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setAcceptThirdPartyCookies(web, false);

        swipe.setColorSchemeColors(0xFFB3122F);
        swipe.setOnRefreshListener(() -> {
            if (isOffline()) web.loadUrl(BuildConfig.APP_URL); else web.reload();
        });
        // only allow pull-to-refresh when the page is scrolled to the very top
        swipe.setOnChildScrollUpCallback((parent, child) -> web.getScrollY() > 0);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return handleUrl(request.getUrl());
            }

            @Override
            public void onPageStarted(WebView view, String url, Bitmap favicon) {
                if (!url.startsWith("file:")) handler.postDelayed(slowHint, 7000);
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                handler.removeCallbacks(slowHint);
                swipe.setRefreshing(false);
                splash.setVisibility(View.GONE);
                CookieManager.getInstance().flush();
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    view.loadUrl(OFFLINE_URL);
                }
            }
        });

        // needed so JS alert()/confirm() (e.g. "Delete this user?") work inside the app
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onJsAlert(WebView view, String url, String message, JsResult result) {
                new AlertDialog.Builder(MainActivity.this).setMessage(message)
                        .setPositiveButton(android.R.string.ok, (d, w) -> result.confirm())
                        .setOnCancelListener(d -> result.cancel()).show();
                return true;
            }

            @Override
            public boolean onJsConfirm(WebView view, String url, String message, JsResult result) {
                new AlertDialog.Builder(MainActivity.this).setMessage(message)
                        .setPositiveButton(android.R.string.ok, (d, w) -> result.confirm())
                        .setNegativeButton(android.R.string.cancel, (d, w) -> result.cancel())
                        .setOnCancelListener(d -> result.cancel()).show();
                return true;
            }
        });

        if (savedInstanceState != null) {
            web.restoreState(savedInstanceState);
        } else {
            web.loadUrl(BuildConfig.APP_URL);
        }
    }

    private boolean isOffline() {
        String u = web.getUrl();
        return u != null && u.startsWith("file:");
    }

    private boolean handleUrl(Uri uri) {
        String scheme = uri.getScheme() == null ? "" : uri.getScheme();
        if (scheme.equals("bc")) {                       // "Try again" button on offline page
            splash.setVisibility(View.VISIBLE);
            splashMsg.setText(R.string.loading);
            web.loadUrl(BuildConfig.APP_URL);
            return true;
        }
        if (scheme.equals("http") || scheme.equals("https")) {
            if (appHost != null && appHost.equalsIgnoreCase(uri.getHost())) return false; // stay in app
            openExternal(new Intent(Intent.ACTION_VIEW, uri));
            return true;
        }
        if (scheme.equals("tel")) {
            openExternal(new Intent(Intent.ACTION_DIAL, uri));
            return true;
        }
        openExternal(new Intent(Intent.ACTION_VIEW, uri)); // mailto:, sms:, whatsapp: ...
        return true;
    }

    private void openExternal(Intent i) {
        try { startActivity(i); } catch (Exception ignored) { }
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (web.canGoBack() && !isOffline()) web.goBack(); else super.onBackPressed();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override protected void onResume() { super.onResume(); web.onResume(); }

    @Override protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
        web.onPause();
    }

    @Override protected void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        web.destroy();
        super.onDestroy();
    }
}
