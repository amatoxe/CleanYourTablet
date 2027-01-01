package com.cleanyourtablet.home;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.AssetManager;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Home layout: built-in kimi-appliance defaults, overlaid by a pushed config.json
 * in the app files directory (same idea as CleanYourTV themes).
 */
final class LauncherConfig {
    static final String FILE_NAME = "config.json";
    static final String PREFS = "launcher_home";
    static final String KEY_PINNED = "pinned";
    static final String KEY_DOCK = "dock";
    static final String KEY_THEME = "theme";
    static final String KEY_STATUS = "show_status";
    static final String KEY_WALLPAPER = "show_wallpaper";
    static final String KEY_MOTION = "reduced_motion";
    static final String KEY_REVISION = "config_revision";

    final String name;
    final String theme;
    final boolean showStatus;
    final boolean showWallpaper;
    final boolean reducedMotion;
    final List<String> pinned;
    final List<String> dock;
    final Map<String, String> labels;
    final List<StatusChip> statusChips;

    static final class StatusChip {
        final String packageName;
        final String label;
        final String kind;

        StatusChip(String packageName, String label, String kind) {
            this.packageName = packageName;
            this.label = label;
            this.kind = kind;
        }
    }

    private LauncherConfig(
            String name,
            String theme,
            boolean showStatus,
            boolean showWallpaper,
            boolean reducedMotion,
            List<String> pinned,
            List<String> dock,
            Map<String, String> labels,
            List<StatusChip> statusChips) {
        this.name = name;
        this.theme = theme;
        this.showStatus = showStatus;
        this.showWallpaper = showWallpaper;
        this.reducedMotion = reducedMotion;
        this.pinned = pinned;
        this.dock = dock;
        this.labels = labels;
        this.statusChips = statusChips;
    }

    static File dir(Context context) {
        File files = context.getFilesDir();
        if (files != null && !files.isDirectory()) {
            files.mkdirs();
        }
        return files;
    }

    static File configFile(Context context) {
        File dir = dir(context);
        return dir == null ? null : new File(dir, FILE_NAME);
    }

    static File wallpaperFile(Context context) {
        File dir = dir(context);
        return dir == null ? null : new File(dir, "wallpaper.jpg");
    }

    static LauncherConfig load(Context context) {
        JSONObject json = readJson(context);
        SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        LauncherConfig parsed = parse(json);
        List<String> pinned = split(prefs.getString(KEY_PINNED, null));
        List<String> dock = split(prefs.getString(KEY_DOCK, null));
        String theme = prefs.getString(KEY_THEME, parsed.theme);
        boolean status = prefs.contains(KEY_STATUS) ? prefs.getBoolean(KEY_STATUS, parsed.showStatus) : parsed.showStatus;
        boolean wallpaper = prefs.contains(KEY_WALLPAPER)
                ? prefs.getBoolean(KEY_WALLPAPER, parsed.showWallpaper)
                : parsed.showWallpaper;
        boolean motion = prefs.contains(KEY_MOTION)
                ? prefs.getBoolean(KEY_MOTION, parsed.reducedMotion)
                : parsed.reducedMotion;
        return new LauncherConfig(
                parsed.name,
                theme == null || theme.isEmpty() ? parsed.theme : theme,
                status,
                wallpaper,
                motion,
                pinned != null ? pinned : parsed.pinned,
                dock != null ? dock : parsed.dock,
                parsed.labels,
                parsed.statusChips);
    }

    static LauncherConfig parse(JSONObject json) {
        if (json == null) {
            json = new JSONObject();
        }
        String name = json.optString("name", "default");
        String theme = json.optString("theme", "dark");
        if (!theme.equals("dark") && !theme.equals("light") && !theme.equals("accent")) {
            theme = "dark";
        }
        boolean showStatus = json.optBoolean("show_status", true);
        boolean showWallpaper = json.optBoolean("show_wallpaper", false);
        boolean reducedMotion = json.optBoolean("reduced_motion", false);
        List<String> pinned = stringList(json.optJSONArray("pinned"));
        List<String> dock = stringList(json.optJSONArray("dock"));
        if (pinned.isEmpty() && !json.has("pinned")) {
            pinned = defaultsPinned();
        }
        if (dock.isEmpty() && !json.has("dock")) {
            dock = defaultsDock();
        }
        Map<String, String> labels = new LinkedHashMap<>();
        JSONObject labelObj = json.optJSONObject("labels");
        if (labelObj != null) {
            Iterator<String> keys = labelObj.keys();
            while (keys.hasNext()) {
                String key = keys.next();
                labels.put(key, labelObj.optString(key, key));
            }
        }
        List<StatusChip> chips = parseStatus(json, name);
        return new LauncherConfig(
                name, theme, showStatus, showWallpaper, reducedMotion,
                pinned, dock, labels, chips);
    }

    private static List<StatusChip> parseStatus(JSONObject json, String name) {
        List<StatusChip> chips = new ArrayList<>();
        JSONArray array = json.optJSONArray("status");
        if (array != null) {
            for (int i = 0; i < array.length(); i++) {
                JSONObject item = array.optJSONObject(i);
                if (item == null) {
                    continue;
                }
                String pkg = item.optString("package", "").trim();
                String kind = item.optString("kind", "").trim();
                String label = item.optString("label", pkg).trim();
                if (pkg.isEmpty() || kind.isEmpty()) {
                    continue;
                }
                chips.add(new StatusChip(pkg, label.isEmpty() ? pkg : label, kind));
            }
            return chips;
        }
        JSONObject legacy = json.optJSONObject("status");
        if (legacy != null) {
            addLegacy(chips, legacy.optString("tailscale", ""), "Tailscale", "vpn");
            addLegacy(chips, legacy.optString("shizuku", ""), "Shizuku", "shizuku");
            addLegacy(chips, legacy.optString("kimi_claw", ""), "Claw", "accessibility");
            return chips;
        }
        if ("kimi-appliance".equals(name)) {
            return kimiStatus();
        }
        return chips;
    }

    private static void addLegacy(List<StatusChip> chips, String pkg, String label, String kind) {
        if (pkg != null && !pkg.trim().isEmpty()) {
            chips.add(new StatusChip(pkg.trim(), label, kind));
        }
    }

    private static List<StatusChip> kimiStatus() {
        List<StatusChip> chips = new ArrayList<>();
        chips.add(new StatusChip("com.tailscale.ipn", "Tailscale", "vpn"));
        chips.add(new StatusChip("moe.shizuku.privileged.api", "Shizuku", "shizuku"));
        chips.add(new StatusChip("com.moonshot.kimiclaw", "Claw", "accessibility"));
        return chips;
    }

    static JSONObject parseText(String text) throws JSONException {
        if (text == null || text.trim().isEmpty()) {
            return new JSONObject();
        }
        return new JSONObject(text);
    }

    void saveUserLayout(Context context, List<String> pinned, List<String> dock) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit()
                .putString(KEY_PINNED, join(pinned))
                .putString(KEY_DOCK, join(dock))
                .apply();
    }

    static void saveSettings(Context context, String theme, boolean status, boolean wallpaper, boolean motion) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit()
                .putString(KEY_THEME, theme)
                .putBoolean(KEY_STATUS, status)
                .putBoolean(KEY_WALLPAPER, wallpaper)
                .putBoolean(KEY_MOTION, motion)
                .apply();
    }

    static boolean hasUserLayout(Context context) {
        SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        return prefs.contains(KEY_PINNED) || prefs.contains(KEY_DOCK);
    }

    /**
     * Remove an uninstalled package from the saved user pins only.
     * The pushed config.json is left alone, so a config pin can show again
     * after the app is reinstalled.
     */
    static void pruneUserPin(Context context, String packageName) {
        if (packageName == null || packageName.isEmpty() || !hasUserLayout(context)) {
            return;
        }
        LauncherConfig current = load(context);
        current.saveUserLayout(
                context,
                PinLayout.withoutPackage(current.pinned, packageName),
                PinLayout.withoutPackage(current.dock, packageName));
    }

    /**
     * Drop user pins whose package is gone. Covers uninstalls that happened
     * while Home was paused or the launcher process was dead. Disabled apps
     * stay in the saved list and are only hidden at render time.
     */
    static void pruneMissingUserPins(Context context) {
        if (!hasUserLayout(context)) {
            return;
        }
        LauncherConfig current = load(context);
        List<String> pinned = new ArrayList<>();
        List<String> dock = new ArrayList<>();
        for (String packageName : current.pinned) {
            if (Apps.installed(context, packageName)) {
                pinned.add(packageName);
            }
        }
        for (String packageName : current.dock) {
            if (Apps.installed(context, packageName)) {
                dock.add(packageName);
            }
        }
        if (pinned.size() != current.pinned.size() || dock.size() != current.dock.size()) {
            current.saveUserLayout(context, pinned, dock);
        }
    }

    static void clearUserLayout(Context context) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit()
                .remove(KEY_PINNED)
                .remove(KEY_DOCK)
                .apply();
    }

    static void bumpRevision(Context context) {
        SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        prefs.edit().putLong(KEY_REVISION, prefs.getLong(KEY_REVISION, 0) + 1).apply();
        clearUserLayout(context);
    }

    static long revision(Context context) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getLong(KEY_REVISION, 0);
    }

    String labelFor(String packageName, String fallback) {
        String custom = labels.get(packageName);
        if (custom != null && !custom.isEmpty()) {
            return custom;
        }
        return fallback == null || fallback.isEmpty() ? packageName : fallback;
    }

    private static JSONObject readJson(Context context) {
        File file = configFile(context);
        if (file != null && file.isFile()) {
            try {
                return parseText(readFile(file));
            } catch (Exception ignored) {
                // Fall through to the built-in default.
            }
        }
        try {
            return parseText(readAsset(context.getAssets(), FILE_NAME));
        } catch (Exception ignored) {
            return new JSONObject();
        }
    }

    private static List<String> defaultsPinned() {
        List<String> pinned = new ArrayList<>();
        pinned.add("com.android.chrome");
        pinned.add("com.google.android.apps.nbu.files");
        pinned.add("com.android.settings");
        return pinned;
    }

    private static List<String> defaultsDock() {
        return new ArrayList<>();
    }

    private static List<String> stringList(JSONArray array) {
        List<String> out = new ArrayList<>();
        if (array == null) {
            return out;
        }
        for (int i = 0; i < array.length(); i++) {
            String value = array.optString(i, "").trim();
            if (!value.isEmpty() && !out.contains(value)) {
                out.add(value);
            }
        }
        return out;
    }

    private static List<String> split(String raw) {
        if (raw == null) {
            return null;
        }
        List<String> out = new ArrayList<>();
        if (raw.isEmpty()) {
            return out;
        }
        for (String part : raw.split(",")) {
            String value = part.trim();
            if (!value.isEmpty() && !out.contains(value)) {
                out.add(value);
            }
        }
        return out;
    }

    private static String join(List<String> values) {
        StringBuilder builder = new StringBuilder();
        for (int i = 0; i < values.size(); i++) {
            if (i > 0) {
                builder.append(',');
            }
            builder.append(values.get(i));
        }
        return builder.toString();
    }

    private static String readFile(File file) throws IOException {
        try (FileInputStream in = new FileInputStream(file)) {
            return readStream(in);
        }
    }

    private static String readAsset(AssetManager assets, String name) throws IOException {
        try (InputStream in = assets.open(name)) {
            return readStream(in);
        }
    }

    private static String readStream(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[4096];
        int n;
        while ((n = in.read(buf)) >= 0) {
            out.write(buf, 0, n);
        }
        return out.toString(StandardCharsets.UTF_8.name());
    }

    static void writeConfig(Context context, byte[] bytes) throws IOException {
        File file = configFile(context);
        if (file == null) {
            throw new IOException("No files dir");
        }
        File parent = file.getParentFile();
        if (parent != null && !parent.isDirectory() && !parent.mkdirs()) {
            throw new IOException("Cannot create " + parent);
        }
        try (FileOutputStream out = new FileOutputStream(file)) {
            out.write(bytes);
        }
        bumpRevision(context);
    }
}
