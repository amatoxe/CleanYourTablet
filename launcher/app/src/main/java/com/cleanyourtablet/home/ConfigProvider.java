// Adapted from CleanYourTV ThemeProvider (https://github.com/Gathin23/cleanyourtv).
// MIT License, Copyright (c) 2026 Gathin. See THIRD_PARTY_LICENSES.
package com.cleanyourtablet.home;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;

import java.io.File;
import java.io.FileNotFoundException;
import java.util.List;

/**
 * Lets {@code cyt launcher push-config} write config.json into the app files dir.
 * Callers must hold WRITE_SECURE_SETTINGS, which the adb shell has.
 *
 * Structure borrowed from CleanYourTV ThemeProvider (MIT, Copyright (c) 2026 Gathin).
 */
public class ConfigProvider extends ContentProvider {

    private File file(Uri uri) throws FileNotFoundException {
        List<String> segments = uri.getPathSegments();
        if (segments == null || segments.size() != 1) {
            throw new FileNotFoundException(String.valueOf(uri));
        }
        String name = segments.get(0);
        if (!LauncherConfig.FILE_NAME.equals(name) && !"wallpaper.jpg".equals(name)) {
            throw new FileNotFoundException(String.valueOf(uri));
        }
        File dir = LauncherConfig.dir(getContext());
        if (dir == null) {
            throw new FileNotFoundException("no files dir");
        }
        return new File(dir, name);
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        File target = file(uri);
        if (mode != null && mode.contains("w")) {
            LauncherConfig.bumpRevision(getContext());
            return ParcelFileDescriptor.open(
                    target,
                    ParcelFileDescriptor.MODE_WRITE_ONLY
                            | ParcelFileDescriptor.MODE_CREATE
                            | ParcelFileDescriptor.MODE_TRUNCATE);
        }
        return ParcelFileDescriptor.open(target, ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override
    public int delete(Uri uri, String selection, String[] selectionArgs) {
        try {
            boolean deleted = file(uri).delete();
            if (deleted) {
                LauncherConfig.bumpRevision(getContext());
            }
            return deleted ? 1 : 0;
        } catch (FileNotFoundException e) {
            return 0;
        }
    }

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public String getType(Uri uri) {
        return "application/json";
    }

    @Override
    public Cursor query(Uri uri, String[] projection, String selection, String[] selectionArgs, String sortOrder) {
        return null;
    }

    @Override
    public Uri insert(Uri uri, ContentValues values) {
        return null;
    }

    @Override
    public int update(Uri uri, ContentValues values, String selection, String[] selectionArgs) {
        return 0;
    }
}
