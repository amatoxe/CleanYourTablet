package com.cleanyourtablet.home;

import android.app.Application;

public class HomeApp extends Application {
    @Override
    public void onCreate() {
        super.onCreate();
        Status.startShizukuWatch();
    }
}
