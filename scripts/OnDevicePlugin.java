package com.bento.atreus;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import androidx.activity.result.ActivityResult;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Enumeration;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.zip.ZipEntry;
import java.util.zip.ZipException;
import java.util.zip.ZipFile;

/**
 * Atreus without a server: the page's requests go to the server's own Python code inside the
 * app (backend/on_device.py), and backups leave and enter through Android's file picker.
 * Put into the generated project by scripts/android_on_device.py.
 */
@CapacitorPlugin(name = "OnDevice")
public class OnDevicePlugin extends Plugin {

    // The page waits for some requests while it sends others. They outlive a turn of the screen.
    private static final ExecutorService THREADS = Executors.newCachedThreadPool();

    static File folder(Context context) {
        return new File(context.getFilesDir(), "atreus");
    }

    /** Started once in a process, by the page or by ShareJob. */
    static Python python(Context context) {
        synchronized (THREADS) {
            if (!Python.isStarted()) Python.start(new AndroidPlatform(context.getApplicationContext()));
        }
        return Python.getInstance();
    }

    private File backups() {
        return new File(folder(getContext()), "backups");
    }

    /** `{method, path, body}`, answered with `{status, body}`. */
    @PluginMethod
    public void request(PluginCall call) {
        inBackground(call, () -> {
            String method = call.getString("method", "GET"), path = call.getString("path", "");
            String answer = python(getContext()).getModule("backend.on_device").callAttr("request",
                folder(getContext()).getPath(), method, path, call.getString("body")).toString();
            // Planned before the page knows that it is saved: the app may be gone a moment later
            if (!method.equals("GET") && !path.startsWith("/api/phone-sync/")) ShareJob.soon(getContext());
            call.resolve(new JSObject(answer));
        });
    }

    /** `{address, token}` of the server that gets the changes after the app is closed, or an empty address. */
    @PluginMethod
    public void shareWhileClosed(PluginCall call) {
        ShareJob.shareWith(getContext(), call.getString("address", ""), call.getString("token", ""));
        call.resolve();
    }

    /** Copies the backup `{filename}` to where the user says. Answers `{saved}`, false if they said nowhere. */
    @PluginMethod
    public void saveBackup(PluginCall call) {
        String name = call.getString("filename", "");
        // As the backend lists them: a plain name, so nothing else of the app's can be copied out
        if (!name.endsWith(".zip") || !name.equals(new File(name).getName()) || !new File(backups(), name).isFile()) {
            call.reject("There is no such backup");
            return;
        }
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType("application/zip").putExtra(Intent.EXTRA_TITLE, name);
        openPicker(call, intent, "backupPlaced");
    }

    @ActivityCallback
    private void backupPlaced(PluginCall call, ActivityResult result) {
        if (call == null) return;
        Uri place = chosen(result);
        if (place == null) {
            call.resolve(new JSObject().put("saved", false));
            return;
        }
        inBackground(call, () -> {
            try (InputStream from = new FileInputStream(new File(backups(), call.getString("filename")));
                 OutputStream to = getContext().getContentResolver().openOutputStream(place, "wt")) {
                copy(from, to);
            }
            call.resolve(new JSObject().put("saved", true));
        });
    }

    /** Adds a file the user picks to the backups. Answers `{filename}`, null if they picked none. */
    @PluginMethod
    public void openBackup(PluginCall call) {
        // Some file managers give a zip another type. The restore refuses what is not one.
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
        openPicker(call, intent, "backupPicked");
    }

    @ActivityCallback
    private void backupPicked(PluginCall call, ActivityResult result) {
        if (call == null) return;
        Uri picked = chosen(result);
        if (picked == null) {
            call.resolve(new JSObject().put("filename", JSObject.NULL));
            return;
        }
        inBackground(call, () -> {
            String name = "opened_backup_"
                + new SimpleDateFormat("yyyy-MM-dd_HHmmss", Locale.ROOT).format(new Date()) + ".zip";
            // Named as a backup only once it is whole
            File partial = File.createTempFile("opened", ".tmp", getContext().getCacheDir());
            try {
                try (InputStream from = getContext().getContentResolver().openInputStream(picked);
                     OutputStream to = new FileOutputStream(partial)) {
                    copy(from, to);
                }
                requireBackup(partial);
                backups().mkdirs();
                if (!partial.renameTo(new File(backups(), name))) throw new IOException("The phone could not store it");
            } finally {
                partial.delete();
            }
            call.resolve(new JSObject().put("filename", name));
        });
    }

    private void openPicker(PluginCall call, Intent intent, String callback) {
        try {
            startActivityForResult(call, intent, callback);
        } catch (ActivityNotFoundException error) {
            call.reject("This phone has no app for choosing files");
        }
    }

    /** Any file can be picked, and one that is no backup must not stay in the app. */
    private static void requireBackup(File file) throws IOException {
        try (ZipFile zip = new ZipFile(file)) {
            for (Enumeration<? extends ZipEntry> entries = zip.entries(); entries.hasMoreElements(); ) {
                if (entries.nextElement().getName().endsWith(".md")) return;
            }
        } catch (ZipException error) {
            // said below
        }
        throw new IOException("It is not a backup of Atreus");
    }

    private static Uri chosen(ActivityResult result) {
        Intent data = result.getData();
        return result.getResultCode() == Activity.RESULT_OK && data != null ? data.getData() : null;
    }

    private static void copy(InputStream from, OutputStream to) throws IOException {
        if (from == null || to == null) throw new FileNotFoundException("The file could not be opened");
        byte[] part = new byte[64 * 1024];
        for (int length; (length = from.read(part)) != -1; ) to.write(part, 0, length);
    }

    private interface Work {
        void run() throws Exception;
    }

    private void inBackground(PluginCall call, Work work) {
        THREADS.execute(() -> {
            try {
                work.run();
            } catch (Exception error) {
                call.reject(error.getMessage() == null ? error.toString() : error.getMessage(), error);
            }
        });
    }
}
