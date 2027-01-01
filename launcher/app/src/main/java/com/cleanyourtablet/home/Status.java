package com.cleanyourtablet.home;

import android.content.Context;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.provider.Settings;

import rikka.shizuku.Shizuku;

/** Local-only status. No network calls. */
final class Status {
    private static volatile boolean watching;
    private static volatile Runnable onShizukuChanged;

    private static final Shizuku.OnBinderReceivedListener RECEIVED = () -> {
        Runnable callback = onShizukuChanged;
        if (callback != null) {
            callback.run();
        }
    };

    private static final Shizuku.OnBinderDeadListener DEAD = () -> {
        Runnable callback = onShizukuChanged;
        if (callback != null) {
            callback.run();
        }
    };

    private Status() {}

    static void startShizukuWatch() {
        if (watching) {
            return;
        }
        watching = true;
        try {
            Shizuku.addBinderReceivedListenerSticky(RECEIVED);
            Shizuku.addBinderDeadListener(DEAD);
        } catch (Throwable ignored) {
            watching = false;
        }
    }

    static void setShizukuChangedListener(Runnable listener) {
        onShizukuChanged = listener;
    }

    static boolean vpnUp(Context context) {
        try {
            ConnectivityManager cm = (ConnectivityManager) context.getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm == null) {
                return false;
            }
            Network[] networks = cm.getAllNetworks();
            if (networks == null) {
                return false;
            }
            for (Network network : networks) {
                NetworkCapabilities caps = cm.getNetworkCapabilities(network);
                if (caps != null && caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) {
                    return true;
                }
            }
        } catch (RuntimeException ignored) {
        }
        return false;
    }

    /**
     * True when Shizuku Next is installed and its server binder is alive.
     * Uses the official {@link Shizuku#pingBinder()} check. That call needs the
     * binder ShizukuProvider receives; it does not need a user grant, and this
     * method never requests one.
     */
    static boolean shizukuRunning(Context context, String packageName) {
        try {
            context.getPackageManager().getPackageInfo(packageName, 0);
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        } catch (RuntimeException e) {
            return false;
        }
        try {
            startShizukuWatch();
            return Shizuku.pingBinder();
        } catch (Throwable ignored) {
            return false;
        }
    }

    static boolean kimiClawEnabled(Context context, String packageName) {
        try {
            String enabled = Settings.Secure.getString(
                    context.getContentResolver(),
                    Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
            if (enabled != null && enabled.contains(packageName)) {
                return true;
            }
        } catch (RuntimeException ignored) {
        }
        return false;
    }
}
