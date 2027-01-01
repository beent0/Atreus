package com.bento.atreus;

import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

/**
 * Text shared from another app reaches the web page as atreus://shared?title=…&text=…, the way
 * a link does: by getLaunchUrl at a cold start, by appUrlOpen while the app is open (#271).
 * Copied over the generated activity by scripts/android_share.py.
 */
public class MainActivity extends BridgeActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        registerPlugin(OnDevicePlugin.class); // before the page is loaded
        Intent intent = getIntent();
        if (Intent.ACTION_SEND.equals(intent.getAction())) {
            // Android hands the same share over again when it restores the app
            boolean again = savedInstanceState != null
                || (intent.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0;
            setIntent(again ? new Intent(Intent.ACTION_MAIN) : asLink(intent));
        }
        super.onCreate(savedInstanceState);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(asLink(intent));
    }

    private Intent asLink(Intent intent) {
        if (!Intent.ACTION_SEND.equals(intent.getAction())) return intent;
        Uri link = new Uri.Builder()
            .scheme("atreus")
            .authority("shared")
            .appendQueryParameter("title", extra(intent, Intent.EXTRA_SUBJECT))
            .appendQueryParameter("text", extra(intent, Intent.EXTRA_TEXT))
            // Tells this share from an earlier one of the same words
            .appendQueryParameter("at", String.valueOf(System.currentTimeMillis()))
            .build();
        return new Intent(Intent.ACTION_VIEW, link, this, MainActivity.class);
    }

    private static String extra(Intent intent, String name) {
        CharSequence value = intent.getCharSequenceExtra(name);
        return value == null ? "" : value.toString();
    }
}
