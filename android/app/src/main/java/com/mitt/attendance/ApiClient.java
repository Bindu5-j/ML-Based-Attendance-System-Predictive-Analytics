package com.mitt.attendance;

import android.content.ContentResolver;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.net.URLEncoder;
import java.net.UnknownHostException;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Talks to the same FastAPI backend that the website uses.
 * All network work runs on a background thread; results are delivered on the main (UI) thread.
 */
public final class ApiClient {

    /** Called on the UI thread with either a result or an error. */
    public interface Callback {
        void onSuccess(JSONObject result);

        void onError(ApiException error);
    }

    /** An HTTP or network failure with a message that can be shown to the student. */
    public static final class ApiException extends Exception {
        private static final long serialVersionUID = 1L;
        public final int status; // 0 = could not reach the server

        public ApiException(int status, String message) {
            super(message);
            this.status = status;
        }
    }

    private static final ExecutorService POOL = Executors.newFixedThreadPool(4);
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final int CONNECT_TIMEOUT_MS = 6000;
    private static final int READ_TIMEOUT_MS = 12000;
    private static final int UPLOAD_READ_TIMEOUT_MS = 25000;
    public static final long MAX_UPLOAD_BYTES = 5L * 1024 * 1024;
    private static final java.util.concurrent.ConcurrentHashMap<String, java.util.List<Callback>> IN_FLIGHT_GETS =
            new java.util.concurrent.ConcurrentHashMap<>();

    private final String baseUrl;
    private final String token;

    public ApiClient(String baseUrl, String token) {
        this.baseUrl = Format.normalizeServerUrl(baseUrl) + "/api";
        this.token = token;
    }

    // ---------------------------------------------------------------- public calls
    public void get(String path, Map<String, String> query, Callback cb) {
        String fullPath;
        try {
            fullPath = path + queryString(query);
        } catch (IOException e) {
            MAIN.post(() -> cb.onError(new ApiException(0, "Invalid request parameters.")));
            return;
        }
        String dedupKey = baseUrl + fullPath + "|" + (token == null ? "" : token.hashCode());
        synchronized (IN_FLIGHT_GETS) {
            java.util.List<Callback> waiting = IN_FLIGHT_GETS.get(dedupKey);
            if (waiting != null) {
                waiting.add(cb);
                return;
            }
            java.util.List<Callback> list = new java.util.ArrayList<>();
            list.add(cb);
            IN_FLIGHT_GETS.put(dedupKey, list);
        }
        run(() -> request("GET", fullPath, null, null, READ_TIMEOUT_MS), new Callback() {
            @Override
            public void onSuccess(JSONObject result) {
                java.util.List<Callback> callbacks;
                synchronized (IN_FLIGHT_GETS) {
                    callbacks = IN_FLIGHT_GETS.remove(dedupKey);
                }
                if (callbacks != null) {
                    for (Callback c : callbacks) c.onSuccess(result);
                }
            }

            @Override
            public void onError(ApiException error) {
                java.util.List<Callback> callbacks;
                synchronized (IN_FLIGHT_GETS) {
                    callbacks = IN_FLIGHT_GETS.remove(dedupKey);
                }
                if (callbacks != null) {
                    for (Callback c : callbacks) c.onError(error);
                }
            }
        });
    }

    public void postJson(String path, JSONObject body, Callback cb) {
        run(() -> request("POST", path, body.toString().getBytes(StandardCharsets.UTF_8), "application/json", READ_TIMEOUT_MS), cb);
    }

    /** Synchronous GET used by WorkManager and Repository background threads. */
    public JSONObject getSync(String path, Map<String, String> query) throws ApiException {
        try {
            return request("GET", path + queryString(query), null, null, READ_TIMEOUT_MS);
        } catch (UnknownHostException | java.net.ConnectException e) {
            throw new ApiException(0, "Unable to connect right now");
        } catch (SocketTimeoutException e) {
            throw new ApiException(0, "Connection timed out");
        } catch (IOException | JSONException e) {
            throw new ApiException(0, "Network error");
        }
    }

    /** Fast internal health check (2.5s timeout) used by background sync to detect backend availability. */
    public boolean isServerReachable() {
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(baseUrl + "/health").openConnection();
            conn.setRequestMethod("GET");
            conn.setConnectTimeout(2500);
            conn.setReadTimeout(2500);
            int code = conn.getResponseCode();
            return code >= 200 && code < 500;
        } catch (IOException e) {
            return false;
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    /** Synchronous multipart upload from a persisted local file (used by WorkManager queue). */
    public JSONObject postMultipartFileSync(String path, Map<String, String> fields, String fileField,
                                            java.io.File file, String displayName) throws ApiException {
        try {
            String boundary = "----Attendance" + UUID.randomUUID().toString().replace("-", "");
            ByteArrayOutputStream body = new ByteArrayOutputStream();
            for (Map.Entry<String, String> e : fields.entrySet()) {
                write(body, "--" + boundary + "\r\n");
                write(body, "Content-Disposition: form-data; name=\"" + e.getKey() + "\"\r\n\r\n");
                write(body, e.getValue() + "\r\n");
            }
            if (file != null && file.exists()) {
                String safeName = displayName == null ? file.getName() : displayName.replace("\"", "");
                String lower = safeName.toLowerCase(java.util.Locale.ROOT);
                String type = lower.endsWith(".pdf") ? "application/pdf"
                        : lower.endsWith(".png") ? "image/png" : "image/jpeg";
                write(body, "--" + boundary + "\r\n");
                write(body, "Content-Disposition: form-data; name=\"" + fileField + "\"; filename=\"" + safeName + "\"\r\n");
                write(body, "Content-Type: " + type + "\r\n\r\n");
                try (java.io.FileInputStream in = new java.io.FileInputStream(file)) {
                    byte[] buf = new byte[8192];
                    long total = 0;
                    int n;
                    while ((n = in.read(buf)) > 0) {
                        total += n;
                        if (total > MAX_UPLOAD_BYTES) throw new ApiException(413, "The file is larger than 5 MB");
                        body.write(buf, 0, n);
                    }
                }
                write(body, "\r\n");
            }
            write(body, "--" + boundary + "--\r\n");
            return request("POST", path, body.toByteArray(), "multipart/form-data; boundary=" + boundary,
                    UPLOAD_READ_TIMEOUT_MS);
        } catch (ApiException e) {
            throw e;
        } catch (UnknownHostException | java.net.ConnectException e) {
            throw new ApiException(0, "Unable to connect right now");
        } catch (SocketTimeoutException e) {
            throw new ApiException(0, "Connection timed out");
        } catch (IOException | JSONException e) {
            throw new ApiException(0, "Upload failed");
        }
    }

    /**
     * Multipart upload, used for absence reasons. {@code fileUri} may be null (no attachment).
     */
    public void postMultipart(String path, Map<String, String> fields, ContentResolver resolver, Uri fileUri,
                              String fileName, Callback cb) {
        postMultipart(path, fields, "attachment", resolver, fileUri, fileName, cb);
    }

    /** Multipart form upload; fileField is the form name of the file (e.g. "attachment", "certificate"). */
    public void postMultipart(String path, Map<String, String> fields, String fileField, ContentResolver resolver,
                              Uri fileUri, String fileName, Callback cb) {
        run(() -> {
            String boundary = "----Attendance" + UUID.randomUUID().toString().replace("-", "");
            ByteArrayOutputStream body = new ByteArrayOutputStream();
            for (Map.Entry<String, String> e : fields.entrySet()) {
                write(body, "--" + boundary + "\r\n");
                write(body, "Content-Disposition: form-data; name=\"" + e.getKey() + "\"\r\n\r\n");
                write(body, e.getValue() + "\r\n");
            }
            if (fileUri != null) {
                String type = resolver.getType(fileUri);
                if (type == null) type = "application/octet-stream";
                String safeName = fileName == null ? "attachment" : fileName.replace("\"", "");
                write(body, "--" + boundary + "\r\n");
                write(body, "Content-Disposition: form-data; name=\"" + fileField + "\"; filename=\"" + safeName + "\"\r\n");
                write(body, "Content-Type: " + type + "\r\n\r\n");
                try (InputStream in = resolver.openInputStream(fileUri)) {
                    if (in == null) throw new ApiException(0, "Could not open the selected file");
                    byte[] buf = new byte[8192];
                    long total = 0;
                    int n;
                    while ((n = in.read(buf)) > 0) {
                        total += n;
                        if (total > MAX_UPLOAD_BYTES) throw new ApiException(413, "The file is larger than 5 MB");
                        body.write(buf, 0, n);
                    }
                }
                write(body, "\r\n");
            }
            write(body, "--" + boundary + "--\r\n");
            return request("POST", path, body.toByteArray(), "multipart/form-data; boundary=" + boundary, UPLOAD_READ_TIMEOUT_MS);
        }, cb);
    }

    // ---------------------------------------------------------------- internals
    private interface Work {
        JSONObject call() throws ApiException, IOException, JSONException;
    }

    private void run(Work work, Callback cb) {
        POOL.execute(() -> {
            try {
                JSONObject result = work.call();
                MAIN.post(() -> cb.onSuccess(result));
            } catch (ApiException e) {
                MAIN.post(() -> cb.onError(e));
            } catch (UnknownHostException | java.net.ConnectException e) {
                MAIN.post(() -> cb.onError(new ApiException(0,
                        "Unable to connect right now. Check your internet connection and try again.")));
            } catch (SocketTimeoutException e) {
                MAIN.post(() -> cb.onError(new ApiException(0, "Connection timed out. Please try again.")));
            } catch (IOException e) {
                MAIN.post(() -> cb.onError(new ApiException(0,
                        "Unable to connect right now. Check your internet connection and try again.")));
            } catch (JSONException e) {
                MAIN.post(() -> cb.onError(new ApiException(0, "Unable to process response. Please try again.")));
            }
        });
    }

    private JSONObject request(String method, String path, byte[] body, String contentType, int readTimeoutMs)
            throws IOException, JSONException, ApiException {
        HttpURLConnection conn = (HttpURLConnection) new URL(baseUrl + path).openConnection();
        try {
            conn.setRequestMethod(method);
            conn.setConnectTimeout(CONNECT_TIMEOUT_MS);
            conn.setReadTimeout(readTimeoutMs);
            conn.setRequestProperty("Accept", "application/json");
            if (token != null) conn.setRequestProperty("Authorization", "Bearer " + token);
            if (body != null) {
                conn.setDoOutput(true);
                conn.setRequestProperty("Content-Type", contentType);
                conn.setFixedLengthStreamingMode(body.length);
                try (OutputStream out = conn.getOutputStream()) {
                    out.write(body);
                }
            }
            int status = conn.getResponseCode();
            InputStream stream = status >= 400 ? conn.getErrorStream() : conn.getInputStream();
            String text = stream == null ? "" : readAll(stream);
            if (status >= 400) throw new ApiException(status, errorMessage(status, text));
            if (text.isEmpty()) return new JSONObject();
            String trimmed = text.trim();
            if (trimmed.startsWith("[")) return new JSONObject().put("items", new JSONArray(trimmed));
            return new JSONObject(trimmed);
        } finally {
            conn.disconnect();
        }
    }

    /** Turns FastAPI's {"detail": ...} error bodies into one readable sentence. */
    static String errorMessage(int status, String text) {
        try {
            Object detail = new JSONObject(text).opt("detail");
            if (detail instanceof String) return (String) detail;
            if (detail instanceof JSONObject && ((JSONObject) detail).has("message")) {
                return ((JSONObject) detail).getString("message");
            }
            if (detail instanceof JSONArray) {
                JSONArray arr = (JSONArray) detail;
                StringBuilder sb = new StringBuilder();
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject e = arr.getJSONObject(i);
                    JSONArray loc = e.optJSONArray("loc");
                    String field = loc != null && loc.length() > 0 ? loc.optString(loc.length() - 1) : "";
                    if (sb.length() > 0) sb.append("; ");
                    sb.append(field.replace('_', ' ')).append(": ").append(e.optString("msg").replace("Value error, ", ""));
                }
                return sb.toString();
            }
        } catch (JSONException ignored) {
            // not JSON - fall through
        }
        if (status == 401) return "Please log in again.";
        if (status == 403) return "You are not allowed to do this.";
        if (status >= 500) return "Service is temporarily unavailable. Please try again later.";
        return "Request failed (" + status + ")";
    }

    private static String queryString(Map<String, String> query) throws IOException {
        if (query == null || query.isEmpty()) return "";
        StringBuilder sb = new StringBuilder("?");
        for (Map.Entry<String, String> e : query.entrySet()) {
            if (e.getValue() == null || e.getValue().isEmpty()) continue;
            if (sb.length() > 1) sb.append('&');
            sb.append(URLEncoder.encode(e.getKey(), "UTF-8")).append('=').append(URLEncoder.encode(e.getValue(), "UTF-8"));
        }
        return sb.length() > 1 ? sb.toString() : "";
    }

    private static String readAll(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        in.close();
        return out.toString("UTF-8");
    }

    private static void write(ByteArrayOutputStream out, String s) {
        byte[] b = s.getBytes(StandardCharsets.UTF_8);
        out.write(b, 0, b.length);
    }
}
