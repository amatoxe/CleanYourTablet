package com.cleanyourtablet.home;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.drawable.Drawable;
import android.net.Uri;
import android.provider.Settings;

import java.text.Collator;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;

final class Apps {
    static final class Entry {
        final String packageName;
        final String label;
        final Drawable icon;

        Entry(String packageName, String label, Drawable icon) {
            this.packageName = packageName;
            this.label = label;
            this.icon = icon;
        }
    }

    private Apps() {}

    static boolean installed(Context context, String packageName) {
        try {
            context.getPackageManager().getPackageInfo(packageName, 0);
            return true;
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        }
    }

    /** Installed and not disabled. Missing or disabled packages are skipped. */
    static boolean available(Context context, String packageName) {
        if (packageName == null || packageName.isEmpty()) {
            return false;
        }
        PackageManager pm = context.getPackageManager();
        try {
            pm.getPackageInfo(packageName, 0);
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        } catch (RuntimeException e) {
            return false;
        }
        try {
            int setting = pm.getApplicationEnabledSetting(packageName);
            if (setting == PackageManager.COMPONENT_ENABLED_STATE_DISABLED
                    || setting == PackageManager.COMPONENT_ENABLED_STATE_DISABLED_USER
                    || setting == PackageManager.COMPONENT_ENABLED_STATE_DISABLED_UNTIL_USED) {
                return false;
            }
            return pm.getApplicationInfo(packageName, 0).enabled;
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        } catch (RuntimeException e) {
            return false;
        }
    }

    static Intent launchIntent(Context context, String packageName) {
        PackageManager pm = context.getPackageManager();
        Intent launch = pm.getLaunchIntentForPackage(packageName);
        if (launch != null) {
            launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            return launch;
        }
        if ("com.android.settings".equals(packageName)) {
            Intent settings = new Intent(Settings.ACTION_SETTINGS);
            settings.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            return settings;
        }
        return null;
    }

    static boolean open(Context context, String packageName) {
        Intent intent = launchIntent(context, packageName);
        if (intent == null) {
            return false;
        }
        try {
            context.startActivity(intent);
            return true;
        } catch (RuntimeException e) {
            return false;
        }
    }

    static void openAppInfo(Context context, String packageName) {
        Intent intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
        intent.setData(Uri.fromParts("package", packageName, null));
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            context.startActivity(intent);
        } catch (RuntimeException ignored) {
        }
    }

    static Entry resolve(Context context, String packageName, LauncherConfig config) {
        if (!available(context, packageName) || launchIntent(context, packageName) == null) {
            return null;
        }
        PackageManager pm = context.getPackageManager();
        String label = packageName;
        Drawable icon = pm.getDefaultActivityIcon();
        try {
            label = String.valueOf(pm.getApplicationLabel(pm.getApplicationInfo(packageName, 0)));
            icon = pm.getApplicationIcon(packageName);
        } catch (PackageManager.NameNotFoundException ignored) {
        }
        return new Entry(packageName, config.labelFor(packageName, label), icon);
    }

    static List<Entry> launchable(Context context, LauncherConfig config) {
        PackageManager pm = context.getPackageManager();
        Intent intent = new Intent(Intent.ACTION_MAIN);
        intent.addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> found = pm.queryIntentActivities(intent, 0);
        List<Entry> entries = new ArrayList<>();
        for (ResolveInfo info : found) {
            if (info.activityInfo == null) {
                continue;
            }
            String pkg = info.activityInfo.packageName;
            if (context.getPackageName().equals(pkg)) {
                continue;
            }
            String label = String.valueOf(info.loadLabel(pm));
            Drawable icon = info.loadIcon(pm);
            entries.add(new Entry(pkg, config.labelFor(pkg, label), icon));
        }
        Entry settings = resolve(context, "com.android.settings", config);
        if (settings != null) {
            boolean present = false;
            for (Entry entry : entries) {
                if (entry.packageName.equals(settings.packageName)) {
                    present = true;
                    break;
                }
            }
            if (!present) {
                entries.add(settings);
            }
        }
        final Collator collator = Collator.getInstance();
        Collections.sort(entries, new Comparator<Entry>() {
            @Override
            public int compare(Entry a, Entry b) {
                return collator.compare(a.label, b.label);
            }
        });
        return entries;
    }

    static ComponentName homeComponent(Context context) {
        return new ComponentName(context, HomeActivity.class);
    }
}
