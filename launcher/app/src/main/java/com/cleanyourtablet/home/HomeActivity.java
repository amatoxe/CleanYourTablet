package com.cleanyourtablet.home;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.BroadcastReceiver;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.format.DateFormat;
import android.util.TypedValue;
import android.view.GestureDetector;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.GridLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.File;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;

public class HomeActivity extends Activity {
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable tick = new Runnable() {
        @Override
        public void run() {
            bindClock();
            bindStatus();
            handler.postDelayed(this, 15_000);
        }
    };

    private LauncherConfig config;
    private long seenRevision;
    private FrameLayout root;
    private ImageView wallpaper;
    private LinearLayout content;
    private TextView clock;
    private TextView date;
    private LinearLayout statusRow;
    private GridLayout grid;
    private ScrollView homeScroller;
    private LinearLayout dock;
    private TextView hint;
    private FrameLayout drawer;
    private GestureDetector gestures;
    private String movingPackage;
    private boolean movingDock;
    private int insetTop;
    private int insetBottom;
    private boolean packagesRegistered;
    private Object backCallback;
    private final BroadcastReceiver packageReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(android.content.Context context, Intent intent) {
            onPackageBroadcast(intent);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        Window window = getWindow();
        window.setBackgroundDrawableResource(R.color.home_bg);
        window.addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS);
        window.setStatusBarColor(Color.TRANSPARENT);
        window.setNavigationBarColor(Color.TRANSPARENT);
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            window.setDecorFitsSystemWindows(false);
        } else {
            window.getDecorView().setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                            | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                            | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
        gestures = new GestureDetector(this, new GestureDetector.SimpleOnGestureListener() {
            @Override
            public boolean onFling(MotionEvent e1, MotionEvent e2, float velocityX, float velocityY) {
                if (e1 != null && e2 != null && e1.getY() - e2.getY() > dp(80) && velocityY < -400) {
                    showDrawer();
                    return true;
                }
                if (e1 != null && e2 != null && e2.getY() - e1.getY() > dp(80) && drawerVisible()) {
                    hideDrawer();
                    return true;
                }
                return false;
            }
        });
        buildShell();
        Status.setShizukuChangedListener(() -> handler.post(this::bindStatus));
        registerBackHandler();
        reload();
    }

    @Override
    protected void onResume() {
        super.onResume();
        // Always redraw. An uninstall while Home was paused must not leave a stale tile.
        reload();
        handler.removeCallbacks(tick);
        handler.post(tick);
        registerPackageReceiver();
    }

    @Override
    protected void onPause() {
        handler.removeCallbacks(tick);
        unregisterPackageReceiver();
        super.onPause();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (isHomeIntent(intent)) {
            returnToHomeSurface();
        }
    }

    @Override
    protected void onDestroy() {
        unregisterBackHandler();
        unregisterPackageReceiver();
        Status.setShizukuChangedListener(null);
        super.onDestroy();
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        reload();
    }

    @Override
    public void onBackPressed() {
        // Fallback for API 26-32. API 33+ uses OnBackInvokedDispatcher instead.
        handleBack();
    }

    private void registerBackHandler() {
        if (Build.VERSION.SDK_INT < 33) {
            return;
        }
        backCallback = BackCompat.register(this, this::handleBack);
    }

    private void unregisterBackHandler() {
        if (backCallback == null || Build.VERSION.SDK_INT < 33) {
            return;
        }
        BackCompat.unregister(this, backCallback);
        backCallback = null;
    }

    /** Close the drawer or move mode. Otherwise stay on Home and do not finish. */
    private void handleBack() {
        if (drawerVisible()) {
            hideDrawer();
            return;
        }
        if (movingPackage != null) {
            cancelMove();
        }
    }

    private void returnToHomeSurface() {
        if (drawerVisible()) {
            hideDrawer();
        }
        if (movingPackage != null) {
            cancelMove();
        }
        if (homeScroller != null) {
            homeScroller.scrollTo(0, 0);
        }
    }

    private void cancelMove() {
        movingPackage = null;
        bindHint();
        bindGrid();
        bindDock();
    }

    private static boolean isHomeIntent(Intent intent) {
        return intent != null
                && Intent.ACTION_MAIN.equals(intent.getAction())
                && intent.hasCategory(Intent.CATEGORY_HOME);
    }

    @Override
    public boolean dispatchTouchEvent(MotionEvent ev) {
        gestures.onTouchEvent(ev);
        return super.dispatchTouchEvent(ev);
    }

    private void buildShell() {
        root = new FrameLayout(this);
        wallpaper = new ImageView(this);
        wallpaper.setScaleType(ImageView.ScaleType.CENTER_CROP);
        wallpaper.setVisibility(View.GONE);
        root.addView(wallpaper, match());

        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setOnLongClickListener(v -> {
            openSettings();
            return true;
        });
        root.addView(content, match());

        statusRow = new LinearLayout(this);
        statusRow.setOrientation(LinearLayout.HORIZONTAL);
        statusRow.setGravity(Gravity.CENTER);
        content.addView(statusRow, wrapWidth());

        clock = new TextView(this);
        clock.setTextSize(TypedValue.COMPLEX_UNIT_SP, 72);
        clock.setTypeface(Typeface.create("sans-serif-light", Typeface.NORMAL));
        clock.setGravity(Gravity.CENTER);
        content.addView(clock, wrapWidth());

        date = new TextView(this);
        date.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20);
        date.setGravity(Gravity.CENTER);
        content.addView(date, wrapWidth());

        hint = new TextView(this);
        hint.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        hint.setGravity(Gravity.CENTER);
        content.addView(hint, wrapWidth());

        homeScroller = new ScrollView(this);
        homeScroller.setFillViewport(true);
        ScrollView scroller = homeScroller;
        grid = new GridLayout(this);
        grid.setUseDefaultMargins(false);
        scroller.addView(grid, new ScrollView.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout.LayoutParams gridLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f);
        content.addView(scroller, gridLp);

        dock = new LinearLayout(this);
        dock.setOrientation(LinearLayout.HORIZONTAL);
        dock.setGravity(Gravity.CENTER);
        dock.setBackgroundResource(R.drawable.dock_bg);
        int pad = dp(12);
        dock.setPadding(pad, pad, pad, pad);
        LinearLayout.LayoutParams dockLp = wrapWidth();
        dockLp.gravity = Gravity.CENTER_HORIZONTAL;
        dockLp.topMargin = dp(8);
        content.addView(dock, dockLp);

        TextView apps = pill(getString(R.string.apps));
        apps.setOnClickListener(v -> showDrawer());
        LinearLayout.LayoutParams appsLp = wrapWidth();
        appsLp.gravity = Gravity.CENTER_HORIZONTAL;
        appsLp.topMargin = dp(10);
        appsLp.bottomMargin = dp(8);
        content.addView(apps, appsLp);

        drawer = new FrameLayout(this);
        drawer.setVisibility(View.GONE);
        drawer.setClickable(true);
        root.addView(drawer, match());

        root.setOnApplyWindowInsetsListener((v, insets) -> {
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars());
                insetTop = bars.top;
                insetBottom = bars.bottom;
            } else {
                insetTop = insets.getSystemWindowInsetTop();
                insetBottom = insets.getSystemWindowInsetBottom();
            }
            applyInsets();
            return insets;
        });
        setContentView(root);
    }

    private void reload() {
        LauncherConfig.pruneMissingUserPins(this);
        config = LauncherConfig.load(this);
        seenRevision = LauncherConfig.revision(this);
        applyTheme();
        bindWallpaper();
        bindClock();
        bindStatus();
        bindGrid();
        bindDock();
        bindHint();
        applyInsets();
        if (drawerVisible()) {
            showDrawer();
        }
    }

    private void applyTheme() {
        Palette palette = Palette.of(this, config.theme);
        root.setBackgroundColor(palette.background);
        clock.setTextColor(palette.foreground);
        date.setTextColor(palette.muted);
        hint.setTextColor(palette.muted);
        dock.setBackground(roundRect(palette.dock, dp(32)));
        boolean lightBars = palette.light;
        View decor = getWindow().getDecorView();
        int vis = decor.getSystemUiVisibility();
        if (lightBars) {
            vis |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            if (android.os.Build.VERSION.SDK_INT >= 26) {
                vis |= View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            }
        } else {
            vis &= ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            if (android.os.Build.VERSION.SDK_INT >= 26) {
                vis &= ~View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            }
        }
        decor.setSystemUiVisibility(vis);
    }

    private void bindWallpaper() {
        File file = LauncherConfig.wallpaperFile(this);
        if (config.showWallpaper && file != null && file.isFile()) {
            Bitmap bitmap = BitmapFactory.decodeFile(file.getAbsolutePath());
            if (bitmap != null) {
                wallpaper.setImageBitmap(bitmap);
                wallpaper.setVisibility(View.VISIBLE);
                return;
            }
        }
        wallpaper.setImageDrawable(null);
        wallpaper.setVisibility(View.GONE);
    }

    private void bindClock() {
        Date now = new Date();
        clock.setText(DateFormat.getTimeFormat(this).format(now));
        date.setText(DateFormat.getLongDateFormat(this).format(now));
    }

    private void bindStatus() {
        statusRow.removeAllViews();
        if (config == null || !config.showStatus) {
            statusRow.setVisibility(View.GONE);
            return;
        }
        int shown = 0;
        for (LauncherConfig.StatusChip item : config.statusChips) {
            if (!Apps.available(this, item.packageName)) {
                continue;
            }
            boolean up = Status.chipUp(this, item);
            statusRow.addView(chip(Status.chipText(item, up), up, item.packageName));
            shown++;
        }
        statusRow.setVisibility(shown == 0 ? View.GONE : View.VISIBLE);
    }

    private void registerPackageReceiver() {
        if (packagesRegistered) {
            return;
        }
        IntentFilter filter = new IntentFilter();
        filter.addAction(Intent.ACTION_PACKAGE_ADDED);
        filter.addAction(Intent.ACTION_PACKAGE_REMOVED);
        filter.addAction(Intent.ACTION_PACKAGE_CHANGED);
        filter.addDataScheme("package");
        // Package broadcasts are system broadcasts. On API 33+ a context-registered
        // receiver still needs a flag; NOT_EXPORTED is the right one here.
        if (android.os.Build.VERSION.SDK_INT >= 33) {
            registerReceiver(packageReceiver, filter, android.content.Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(packageReceiver, filter);
        }
        packagesRegistered = true;
    }

    private void onPackageBroadcast(Intent intent) {
        if (intent == null) {
            reload();
            return;
        }
        String action = intent.getAction();
        if (Intent.ACTION_PACKAGE_REMOVED.equals(action)
                && PinLayout.shouldPruneUserPins(intent.getBooleanExtra(Intent.EXTRA_REPLACING, false))) {
            String packageName = intent.getData() != null ? intent.getData().getSchemeSpecificPart() : null;
            LauncherConfig.pruneUserPin(this, packageName);
        }
        reload();
    }

    private void unregisterPackageReceiver() {
        if (!packagesRegistered) {
            return;
        }
        try {
            unregisterReceiver(packageReceiver);
        } catch (RuntimeException ignored) {
        }
        packagesRegistered = false;
    }

    private void bindGrid() {
        grid.removeAllViews();
        int widthDp = widthDp();
        boolean landscape = getResources().getConfiguration().orientation == Configuration.ORIENTATION_LANDSCAPE;
        int columns = GridMetrics.columns(widthDp, landscape);
        grid.setColumnCount(columns);
        int tile = Math.max(GridMetrics.MIN_TILE_DP, GridMetrics.tileSizeDp(widthDp, columns, 48));
        List<Apps.Entry> entries = visible(config.pinned);
        if (entries.isEmpty()) {
            hint.setText(R.string.empty_home);
        }
        for (int i = 0; i < entries.size(); i++) {
            grid.addView(tileView(entries.get(i), tile, false));
        }
    }

    private void bindDock() {
        dock.removeAllViews();
        List<Apps.Entry> entries = visible(config.dock);
        int tile = Math.max(GridMetrics.MIN_TILE_DP, 96);
        for (Apps.Entry entry : entries) {
            dock.addView(tileView(entry, tile, true));
        }
        if (entries.isEmpty()) {
            dock.setVisibility(View.GONE);
        } else {
            dock.setVisibility(View.VISIBLE);
        }
    }

    private void bindHint() {
        if (movingPackage != null) {
            hint.setText(R.string.move_hint);
        } else if (visible(config.pinned).isEmpty()) {
            hint.setText(R.string.empty_home);
        } else {
            hint.setText("");
        }
    }

    private List<Apps.Entry> visible(List<String> packages) {
        List<Apps.Entry> entries = new ArrayList<>();
        for (String pkg : packages) {
            Apps.Entry entry = Apps.resolve(this, pkg, config);
            if (entry != null) {
                entries.add(entry);
            }
        }
        return entries;
    }

    private View tileView(Apps.Entry entry, int sizeDp, boolean inDock) {
        Palette palette = Palette.of(this, config.theme);
        LinearLayout tile = new LinearLayout(this);
        tile.setOrientation(LinearLayout.VERTICAL);
        tile.setGravity(Gravity.CENTER);
        tile.setBackground(roundRect(palette.tile, dp(28)));
        int size = dp(sizeDp);
        GridLayout.LayoutParams gridLp = new GridLayout.LayoutParams();
        gridLp.width = size;
        gridLp.height = size;
        gridLp.setMargins(dp(6), dp(6), dp(6), dp(6));
        LinearLayout.LayoutParams dockLp = new LinearLayout.LayoutParams(size, size);
        dockLp.setMargins(dp(6), 0, dp(6), 0);
        tile.setLayoutParams(inDock ? dockLp : gridLp);
        tile.setPadding(dp(8), dp(10), dp(8), dp(8));
        if (movingPackage != null && movingPackage.equals(entry.packageName)) {
            tile.setAlpha(0.55f);
        } else if (movingPackage != null) {
            tile.setAlpha(0.85f);
        }

        ImageView icon = new ImageView(this);
        icon.setImageDrawable(entry.icon);
        int iconSize = dp(Math.max(48, sizeDp / 2));
        tile.addView(icon, new LinearLayout.LayoutParams(iconSize, iconSize));

        TextView label = new TextView(this);
        label.setText(entry.label);
        label.setTextColor(palette.foreground);
        label.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        label.setGravity(Gravity.CENTER);
        label.setMaxLines(2);
        tile.addView(label);

        tile.setOnClickListener(v -> onTileTap(entry.packageName, inDock));
        tile.setOnLongClickListener(v -> {
            showTileMenu(entry, inDock);
            return true;
        });
        if (!config.reducedMotion && animationsEnabled()) {
            tile.setOnTouchListener((v, event) -> {
                if (event.getAction() == MotionEvent.ACTION_DOWN) {
                    v.animate().scaleX(0.97f).scaleY(0.97f).setDuration(80).start();
                } else if (event.getAction() == MotionEvent.ACTION_UP
                        || event.getAction() == MotionEvent.ACTION_CANCEL) {
                    v.animate().scaleX(1f).scaleY(1f).setDuration(80).start();
                }
                return false;
            });
        }
        return tile;
    }

    private void onTileTap(String packageName, boolean inDock) {
        if (movingPackage != null) {
            swap(movingPackage, movingDock, packageName, inDock);
            movingPackage = null;
            reload();
            return;
        }
        Apps.open(this, packageName);
    }

    private void swap(String fromPkg, boolean fromDock, String toPkg, boolean toDock) {
        List<String> pinned = new ArrayList<>(config.pinned);
        List<String> dockApps = new ArrayList<>(config.dock);
        List<String> from = fromDock ? dockApps : pinned;
        List<String> to = toDock ? dockApps : pinned;
        int fromIndex = from.indexOf(fromPkg);
        int toIndex = to.indexOf(toPkg);
        if (fromIndex < 0 || toIndex < 0) {
            return;
        }
        if (from == to) {
            String tmp = from.get(fromIndex);
            from.set(fromIndex, from.get(toIndex));
            from.set(toIndex, tmp);
        } else {
            from.set(fromIndex, toPkg);
            to.set(toIndex, fromPkg);
        }
        config.saveUserLayout(this, pinned, dockApps);
    }

    private void showTileMenu(Apps.Entry entry, boolean inDock) {
        String[] items = new String[] {
                getString(R.string.move),
                getString(R.string.remove_from_home),
                getString(R.string.app_info)
        };
        new AlertDialog.Builder(this)
                .setTitle(entry.label)
                .setItems(items, (dialog, which) -> {
                    if (which == 0) {
                        movingPackage = entry.packageName;
                        movingDock = inDock;
                        bindHint();
                        bindGrid();
                        bindDock();
                    } else if (which == 1) {
                        removeFromHome(entry.packageName, inDock);
                    } else {
                        Apps.openAppInfo(this, entry.packageName);
                    }
                })
                .setNegativeButton(R.string.cancel, null)
                .show();
    }

    private void removeFromHome(String packageName, boolean inDock) {
        List<String> pinned = new ArrayList<>(config.pinned);
        List<String> dockApps = new ArrayList<>(config.dock);
        if (inDock) {
            dockApps.remove(packageName);
        } else {
            pinned.remove(packageName);
        }
        config.saveUserLayout(this, pinned, dockApps);
        refreshAfterPinChange();
    }

    private void showDrawer() {
        drawer.removeAllViews();
        Palette palette = Palette.of(this, config.theme);
        drawer.setBackgroundColor(palette.background);
        LinearLayout sheet = new LinearLayout(this);
        sheet.setOrientation(LinearLayout.VERTICAL);
        sheet.setPadding(dp(20), insetTop + dp(16), dp(20), insetBottom + dp(16));

        TextView title = new TextView(this);
        title.setText(R.string.apps);
        title.setTextColor(palette.foreground);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 28);
        sheet.addView(title);

        ScrollView scroller = new ScrollView(this);
        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        for (Apps.Entry entry : Apps.launchable(this, config)) {
            list.addView(drawerRow(entry, palette));
        }
        scroller.addView(list);
        sheet.addView(scroller, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        drawer.addView(sheet, match());
        drawer.setVisibility(View.VISIBLE);
    }

    private View drawerRow(Apps.Entry entry, Palette palette) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(8), dp(10), dp(8), dp(10));
        row.setMinimumHeight(dp(72));

        ImageView icon = new ImageView(this);
        icon.setImageDrawable(entry.icon);
        row.addView(icon, new LinearLayout.LayoutParams(dp(48), dp(48)));

        TextView label = new TextView(this);
        label.setText(entry.label);
        label.setTextColor(palette.foreground);
        label.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        LinearLayout.LayoutParams labelLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        labelLp.leftMargin = dp(16);
        row.addView(label, labelLp);

        boolean onHome = isOnHome(entry.packageName);
        TextView action = pill(getString(onHome ? R.string.remove_from_home : R.string.add_to_home));
        action.setOnClickListener(v -> {
            if (onHome) {
                removeFromHome(entry.packageName, config.dock.contains(entry.packageName));
            } else {
                addToHome(entry.packageName, false);
            }
        });
        row.addView(action);

        row.setOnClickListener(v -> {
            hideDrawer();
            Apps.open(this, entry.packageName);
        });
        row.setOnLongClickListener(v -> {
            String pinAction = getString(onHome ? R.string.remove_from_home : R.string.add_to_home);
            new AlertDialog.Builder(this)
                    .setTitle(entry.label)
                    .setItems(new String[] {
                            pinAction,
                            getString(R.string.add_to_dock),
                            getString(R.string.app_info)
                    }, (d, which) -> {
                        if (which == 0) {
                            if (onHome) {
                                removeFromHome(entry.packageName, config.dock.contains(entry.packageName));
                            } else {
                                addToHome(entry.packageName, false);
                            }
                        } else if (which == 1) {
                            addToHome(entry.packageName, true);
                        } else {
                            Apps.openAppInfo(this, entry.packageName);
                        }
                    })
                    .show();
            return true;
        });
        return row;
    }

    private void addToHome(String packageName, boolean toDock) {
        List<String> pinned = new ArrayList<>(config.pinned);
        List<String> dockApps = new ArrayList<>(config.dock);
        if (toDock) {
            if (!dockApps.contains(packageName)) {
                dockApps.add(packageName);
            }
            pinned.remove(packageName);
        } else {
            if (!pinned.contains(packageName)) {
                pinned.add(packageName);
            }
            dockApps.remove(packageName);
        }
        config.saveUserLayout(this, pinned, dockApps);
        refreshAfterPinChange();
    }

    private boolean isOnHome(String packageName) {
        return config.pinned.contains(packageName) || config.dock.contains(packageName);
    }

    private void refreshAfterPinChange() {
        boolean drawerWasOpen = drawerVisible();
        reload();
        if (drawerWasOpen) {
            showDrawer();
        }
    }

    private void hideDrawer() {
        drawer.setVisibility(View.GONE);
        drawer.removeAllViews();
    }

    private boolean drawerVisible() {
        return drawer.getVisibility() == View.VISIBLE;
    }

    private View chip(String text, boolean up, String packageName) {
        TextView chip = new TextView(this);
        chip.setText(text);
        chip.setTextColor(Color.WHITE);
        chip.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        chip.setPadding(dp(12), dp(8), dp(12), dp(8));
        chip.setBackground(roundRect(up ? 0xFF1F6B45 : 0xFF6B2A2A, dp(20)));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.setMargins(dp(4), dp(4), dp(4), dp(4));
        chip.setLayoutParams(lp);
        chip.setMinHeight(dp(40));
        chip.setOnClickListener(v -> Apps.open(this, packageName));
        return chip;
    }

    private TextView pill(String text) {
        Palette palette = Palette.of(this, config == null ? "dark" : config.theme);
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextColor(palette.foreground);
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        view.setPadding(dp(18), dp(10), dp(18), dp(10));
        view.setBackground(roundRect(palette.tile, dp(22)));
        view.setMinHeight(dp(48));
        view.setGravity(Gravity.CENTER);
        return view;
    }

    private void openSettings() {
        startActivity(new Intent(this, SettingsActivity.class));
    }

    private void applyInsets() {
        int side = dp(20);
        content.setPadding(side, insetTop + dp(12), side, insetBottom + dp(8));
    }

    private boolean animationsEnabled() {
        try {
            float scale = Settings.Global.getFloat(getContentResolver(), Settings.Global.ANIMATOR_DURATION_SCALE, 1f);
            return scale > 0f;
        } catch (RuntimeException e) {
            return true;
        }
    }

    private int widthDp() {
        return Math.round(getResources().getConfiguration().screenWidthDp);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private static FrameLayout.LayoutParams match() {
        return new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
    }

    private static LinearLayout.LayoutParams wrapWidth() {
        return new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    }

    private static GradientDrawable roundRect(int color, int radius) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(radius);
        return drawable;
    }

    static final class Palette {
        final int background;
        final int foreground;
        final int muted;
        final int tile;
        final int dock;
        final boolean light;

        Palette(int background, int foreground, int muted, int tile, int dock, boolean light) {
            this.background = background;
            this.foreground = foreground;
            this.muted = muted;
            this.tile = tile;
            this.dock = dock;
            this.light = light;
        }

        static Palette of(Activity activity, String theme) {
            boolean systemDark = (activity.getResources().getConfiguration().uiMode
                    & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
            if ("light".equals(theme)) {
                return new Palette(0xFFF6F1E8, 0xFF1B1A17, 0xFF5E584E, 0xFFFFFFFF, 0xFFE9E1D4, true);
            }
            if ("accent".equals(theme)) {
                return new Palette(0xFF1A120C, 0xFFFFF4E8, 0xFFE0B48A, 0xFF2A1C14, 0xFF241810, false);
            }
            if ("dark".equals(theme) || systemDark) {
                return new Palette(0xFF101114, 0xFFF4F1EA, 0xFFB7B1A6, 0xFF1C1E24, 0xFF181A20, false);
            }
            return new Palette(0xFFF6F1E8, 0xFF1B1A17, 0xFF5E584E, 0xFFFFFFFF, 0xFFE9E1D4, true);
        }
    }
}
