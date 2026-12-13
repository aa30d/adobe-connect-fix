package air.com.adobe.connectpro;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.util.Log;

/**
 * Trampoline that redirects every intent addressed to
 * {@code air.com.adobe.connectpro} (the original Adobe Connect mobile app) to
 * the current app, {@code com.adobe.connect.android.mobile}.
 *
 * <p>The incoming intent is copied verbatim; only its component is cleared
 * (so it cannot bounce back to this app) and its package is retargeted at the
 * new Connect app. Action, data, type, categories, extras and flags are left
 * untouched.</p>
 */
public class MainActivity extends Activity {

    static final String TARGET_PACKAGE = "com.adobe.connect.android.mobile";
    private static final String TAG = "AdobeReconnect";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        Intent forward = new Intent(getIntent());
        forward.setComponent(null);
        forward.setPackage(TARGET_PACKAGE);
        Log.i(TAG, "Redirecting: " + forward);

        try {
            startActivity(forward);
        } catch (ActivityNotFoundException | SecurityException e) {
            Log.i(TAG, "Forward failed (" + e + "); opening Connect directly");
            openConnectInstead();
        }
        finish();
    }

    /**
     * The target activity could not be started (Connect app missing, or it
     * does not handle this action). Open Connect itself when it is installed,
     * otherwise show its store listing so the user can install it.
     */
    private void openConnectInstead() {
        try {
            Intent launch = getPackageManager().getLaunchIntentForPackage(TARGET_PACKAGE);
            if (launch != null) {
                startActivity(launch);
                return;
            }
        } catch (ActivityNotFoundException | SecurityException ignored) {
            // Fall through to the store listing.
        }

        Intent market = new Intent(Intent.ACTION_VIEW,
                Uri.parse("market://details?id=" + TARGET_PACKAGE));
        try {
            startActivity(market);
        } catch (ActivityNotFoundException e) {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW,
                        Uri.parse("https://play.google.com/store/apps/details?id=" + TARGET_PACKAGE)));
            } catch (ActivityNotFoundException ignored) {
                // Nothing to show; just close.
            }
        }
    }
}
