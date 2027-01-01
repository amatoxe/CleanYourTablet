package com.cleanyourtablet.home;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;

public class SettingsActivity extends Activity {
    private static final int PICK_WALLPAPER = 41;
    private LauncherConfig config;
    private String theme;
    private boolean status;
    private boolean wallpaper;
    private boolean motion;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        config = LauncherConfig.load(this);
        theme = config.theme;
        status = config.showStatus;
        wallpaper = config.showWallpaper;
        motion = config.reducedMotion;
        render();
    }

    private void render() {
        HomeActivity.Palette palette = HomeActivity.Palette.of(this, theme);
        ScrollView scroller = new ScrollView(this);
        scroller.setBackgroundColor(palette.background);
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(24);
        column.setPadding(pad, pad, pad, pad);

        TextView title = label(getString(R.string.settings), palette.foreground, 28);
        column.addView(title);

        column.addView(label(getString(R.string.theme), palette.muted, 14));
        column.addView(themeButton(getString(R.string.theme_dark), "dark", palette));
        column.addView(themeButton(getString(R.string.theme_light), "light", palette));
        column.addView(themeButton(getString(R.string.theme_accent), "accent", palette));

        column.addView(toggle(getString(R.string.status_strip), status, palette, checked -> status = checked));
        column.addView(toggle(getString(R.string.wallpaper), wallpaper, palette, checked -> wallpaper = checked));
        column.addView(toggle(getString(R.string.reduced_motion), motion, palette, checked -> motion = checked));

        column.addView(button(getString(R.string.pick_wallpaper), palette, v -> pickWallpaper()));
        column.addView(button(getString(R.string.clear_wallpaper), palette, v -> clearHomeWallpaper()));
        column.addView(button(getString(R.string.choose_home), palette, v -> {
            try {
                startActivity(new Intent(Settings.ACTION_HOME_SETTINGS));
            } catch (RuntimeException e) {
                startActivity(new Intent(Settings.ACTION_SETTINGS));
            }
        }));
        column.addView(button(getString(R.string.open_system_settings), palette, v ->
                startActivity(new Intent(Settings.ACTION_SETTINGS))));
        column.addView(button("Save", palette, v -> saveAndFinish()));

        scroller.addView(column);
        setContentView(scroller);
    }

    private void saveAndFinish() {
        LauncherConfig.saveSettings(this, theme, status, wallpaper, motion);
        finish();
    }

    private void pickWallpaper() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("image/*");
        startActivityForResult(intent, PICK_WALLPAPER);
    }

    private void clearHomeWallpaper() {
        File file = LauncherConfig.wallpaperFile(this);
        if (file != null) {
            file.delete();
        }
        wallpaper = false;
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != PICK_WALLPAPER || resultCode != RESULT_OK || data == null || data.getData() == null) {
            return;
        }
        Uri uri = data.getData();
        File dest = LauncherConfig.wallpaperFile(this);
        if (dest == null) {
            return;
        }
        try (InputStream in = getContentResolver().openInputStream(uri);
             FileOutputStream out = new FileOutputStream(dest)) {
            if (in == null) {
                return;
            }
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) >= 0) {
                out.write(buf, 0, n);
            }
            wallpaper = true;
        } catch (Exception ignored) {
        }
    }

    private TextView label(String text, int color, int sp) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextColor(color);
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        view.setPadding(0, dp(10), 0, dp(6));
        return view;
    }

    private Button themeButton(String text, String value, HomeActivity.Palette palette) {
        Button button = new Button(this);
        button.setText(text);
        button.setAllCaps(false);
        button.setTextColor(palette.foreground);
        button.setBackgroundColor(value.equals(theme) ? 0xFFE8A15A : palette.tile);
        button.setOnClickListener(v -> {
            theme = value;
            render();
        });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(8);
        button.setLayoutParams(lp);
        button.setMinHeight(dp(52));
        return button;
    }

    private Switch toggle(String text, boolean checked, HomeActivity.Palette palette, Toggle listener) {
        Switch sw = new Switch(this);
        sw.setText(text);
        sw.setTextColor(palette.foreground);
        sw.setChecked(checked);
        sw.setMinHeight(dp(56));
        sw.setGravity(Gravity.CENTER_VERTICAL);
        sw.setOnCheckedChangeListener((buttonView, isChecked) -> listener.onToggle(isChecked));
        return sw;
    }

    private Button button(String text, HomeActivity.Palette palette, android.view.View.OnClickListener listener) {
        Button button = new Button(this);
        button.setText(text);
        button.setAllCaps(false);
        button.setTextColor(palette.foreground);
        button.setBackgroundColor(palette.tile);
        button.setOnClickListener(listener);
        button.setMinHeight(dp(52));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(8);
        button.setLayoutParams(lp);
        return button;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private interface Toggle {
        void onToggle(boolean checked);
    }
}
