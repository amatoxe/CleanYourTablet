package com.cleanyourtablet.home;

import android.app.Activity;
import android.window.OnBackInvokedCallback;
import android.window.OnBackInvokedDispatcher;

/** API 33+ back callback. Loaded only after a SDK check so older tablets never touch it. */
final class BackCompat {
    private BackCompat() {}

    static Object register(Activity activity, Runnable onBack) {
        OnBackInvokedCallback callback = onBack::run;
        activity.getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                OnBackInvokedDispatcher.PRIORITY_DEFAULT, callback);
        return callback;
    }

    static void unregister(Activity activity, Object callback) {
        if (callback instanceof OnBackInvokedCallback) {
            activity.getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(
                    (OnBackInvokedCallback) callback);
        }
    }
}
