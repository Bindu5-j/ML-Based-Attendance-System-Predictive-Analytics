package com.mitt.attendance;

import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.animation.DecelerateInterpolator;

/**
 * Screen 1: Branded Splash Screen with smooth launch animation and automatic auth-state routing
 * (restores offline authenticated session cleanly or routes to LoginActivity).
 */
public class SplashActivity extends BaseActivity {

    private static final long SPLASH_DELAY_MS = 650L;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        applyThemeMode(prefs().themeMode());
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_splash);

        View brand = findViewById(R.id.splash_brand);
        if (brand != null) {
            brand.setAlpha(0f);
            brand.setScaleX(0.92f);
            brand.setScaleY(0.92f);
            brand.animate()
                    .alpha(1f)
                    .scaleX(1f)
                    .scaleY(1f)
                    .setDuration(380L)
                    .setInterpolator(new DecelerateInterpolator())
                    .start();
        }

        new Handler(Looper.getMainLooper()).postDelayed(() -> {
            if (gone()) return;
            prefs().enforceRememberPolicyOnColdStart();
            Intent next;
            if (prefs().loggedIn()) {
                next = new Intent(SplashActivity.this, MainActivity.class);
            } else {
                next = new Intent(SplashActivity.this, LoginActivity.class);
            }
            startActivity(next);
            overridePendingTransition(android.R.anim.fade_in, android.R.anim.fade_out);
            finish();
        }, SPLASH_DELAY_MS);
    }
}
