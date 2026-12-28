package com.mitt.attendance;

import android.app.job.JobParameters;
import android.app.job.JobService;

import org.json.JSONObject;

import java.util.HashMap;
import java.util.Map;

/** The periodic background check scheduled by {@link Notices#schedule}. */
public class NoticeJobService extends JobService {

    @Override
    public boolean onStartJob(JobParameters params) {
        Prefs prefs = new Prefs(this);
        if (!prefs.loggedIn()) {
            Notices.cancel(this);
            return false;
        }
        Map<String, String> q = new HashMap<>();
        if (prefs.noticeSince() != null) q.put("since", prefs.noticeSince());
        new ApiClient(prefs.serverUrl(), prefs.token()).get("/me/notifications", q, new ApiClient.Callback() {
            @Override
            public void onSuccess(JSONObject result) {
                Notices.handle(NoticeJobService.this, result);
                jobFinished(params, false);
            }

            @Override
            public void onError(ApiClient.ApiException e) {
                if (e.status == 401) {  // logged out on the server or the token expired
                    Notices.cancel(NoticeJobService.this);
                    jobFinished(params, false);
                } else {
                    jobFinished(params, true);  // server unreachable - Android retries later
                }
            }
        });
        return true;  // the reply arrives later
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return true;
    }
}
