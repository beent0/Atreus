package com.bento.atreus;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;
import com.chaquo.python.Python;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Shares the phone's tasks with the user's server after the app was left: once, a while after the
 * last change, when there is a network, and again later if the server did not answer. With no
 * change there is no job. What is shared is decided by backend/away_sync.py.
 * Put into the generated project by scripts/android_on_device.py.
 */
public class ShareJob extends JobService {

    private static final int ID = 7301;
    // The open app shares within seconds; this is for when it is gone by then
    private static final long AFTER_CHANGE_MS = TimeUnit.MINUTES.toMillis(1);
    // Doubled by Android after each try, up to five hours
    private static final long RETRY_MS = TimeUnit.MINUTES.toMillis(10);
    private static final ExecutorService THREAD = Executors.newSingleThreadExecutor();

    private static SharedPreferences stored(Context context) {
        return context.getSharedPreferences("atreus_sharing", MODE_PRIVATE);
    }

    /** Which server, and the sign-in there. An empty address ends the sharing. */
    static void shareWith(Context context, String address, String token) {
        stored(context).edit().putString("address", address).putString("token", token).apply();
        if (address.isEmpty()) context.getSystemService(JobScheduler.class).cancel(ID);
    }

    /** Something changed on the phone. Asked for again, the wait starts over. */
    static void soon(Context context) {
        if (stored(context).getString("address", "").isEmpty()) return;
        JobInfo job = new JobInfo.Builder(ID, new ComponentName(context, ShareJob.class))
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
            .setMinimumLatency(AFTER_CHANGE_MS)
            .setBackoffCriteria(RETRY_MS, JobInfo.BACKOFF_POLICY_EXPONENTIAL)
            .setPersisted(true) // the phone may be switched off first
            .build();
        try {
            context.getSystemService(JobScheduler.class).schedule(job);
        } catch (RuntimeException error) {
            Log.w("Atreus", "Sharing after the app is closed could not be planned", error); // the change is saved
        }
    }

    @Override
    public boolean onStartJob(JobParameters params) {
        THREAD.execute(() -> {
            boolean again = true;
            try {
                SharedPreferences server = stored(this);
                Sender sender = new Sender(server.getString("address", ""), server.getString("token", ""));
                Python python = OnDevicePlugin.python(this);
                again = "later".equals(python.getModule("backend.on_device")
                    .callAttr("share", OnDevicePlugin.folder(this).getPath(), sender).toString());
            } catch (RuntimeException error) {
                Log.w("Atreus", "Sharing with the server failed", error);
            }
            jobFinished(params, again);
        });
        return true;
    }

    /** Android wants the time back. A round that is cut off loses nothing. */
    @Override
    public boolean onStopJob(JobParameters params) {
        return true;
    }

    /** Asks the server. Called from Python. */
    public static class Sender {

        private final String address;
        private final String token;

        Sender(String address, String token) {
            this.address = address;
            this.token = token;
        }

        public String send(String path, String body) throws JSONException {
            int status = 0;
            String answer = "";
            HttpURLConnection connection = null;
            try {
                connection = (HttpURLConnection) new URL(address + "/api/copies" + path).openConnection();
                connection.setInstanceFollowRedirects(false); // the sign-in is for this address only
                connection.setConnectTimeout(15000);
                connection.setReadTimeout(60000);
                if (!token.isEmpty()) connection.setRequestProperty("Authorization", "Bearer " + token);
                if (body != null) {
                    byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
                    connection.setDoOutput(true);
                    connection.setFixedLengthStreamingMode(bytes.length);
                    connection.setRequestProperty("Content-Type", "application/json");
                    try (OutputStream to = connection.getOutputStream()) {
                        to.write(bytes);
                    }
                }
                int given = connection.getResponseCode();
                try (InputStream from = given < 400 ? connection.getInputStream() : connection.getErrorStream()) {
                    answer = read(from);
                }
                status = given; // only once the answer is whole
            } catch (IOException | RuntimeException error) {
                Log.i("Atreus", "The server did not answer: " + error.getClass().getSimpleName());
            } finally {
                if (connection != null) connection.disconnect();
            }
            return new JSONObject().put("status", status).put("body", answer).toString();
        }

        private static String read(InputStream from) throws IOException {
            if (from == null) return "";
            ByteArrayOutputStream read = new ByteArrayOutputStream();
            byte[] part = new byte[64 * 1024];
            for (int length; (length = from.read(part)) != -1; ) read.write(part, 0, length);
            return new String(read.toByteArray(), StandardCharsets.UTF_8);
        }
    }
}
