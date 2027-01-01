package com.cleanyourtablet.home;

import android.content.Context;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.Bundle;
import android.os.IBinder;
import android.provider.Settings;

/** Local-only status. No network calls. */
final class Status {
    private Status() {}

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

    static boolean shizukuRunning(Context context, String packageName) {
        try {
            context.getPackageManager().getPackageInfo(packageName, 0);
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        } catch (RuntimeException e) {
            return false;
        }
        try {
            Bundle reply = context.getContentResolver().call(
                    Uri.parse("content://" + packageName + ".shizuku"),
                    "getBinder",
                    null,
                    null);
            if (reply == null) {
                return false;
            }
            IBinder binder = reply.getBinder("binder");
            if (binder == null) {
                binder = reply.getBinder("moe.shizuku.privileged.api.intent.extra.BINDER");
            }
            if (binder == null) {
                for (String key : reply.keySet()) {
                    Object value = reply.get(key);
                    if (value instanceof IBinder) {
                        binder = (IBinder) value;
                        break;
                    }
                }
            }
            return binder != null && binder.pingBinder();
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
