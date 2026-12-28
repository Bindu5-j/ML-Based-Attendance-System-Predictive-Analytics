package com.mitt.attendance;

import java.util.Locale;

/** Small text helpers. Pure Java (no Android classes) so they can be unit-tested on the PC. */
public final class Format {
    private Format() {
    }

    private static final String[] MONTHS = {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"};

    /** "http://192.168.1.20:8000/" -> "http://192.168.1.20:8000"; adds http:// if missing. */
    public static String normalizeServerUrl(String url) {
        if (url == null) return "";
        String u = url.trim();
        while (u.endsWith("/")) u = u.substring(0, u.length() - 1);
        if (u.endsWith("/api")) u = u.substring(0, u.length() - 4);
        if (!u.isEmpty() && !u.startsWith("http://") && !u.startsWith("https://")) u = "http://" + u;
        return u;
    }

    /** null-safe percentage text, e.g. 82.5 -> "82.5%"; missing -> "–". */
    public static String percent(Double value) {
        if (value == null || value.isNaN()) return "–";
        return String.format(Locale.US, "%.1f%%", value);
    }

    /** "2026-10-22" -> "22 Oct 2026". Returns the input unchanged if it is not a date. */
    public static String date(String iso) {
        if (iso == null || iso.length() < 10) return iso == null ? "" : iso;
        try {
            int y = Integer.parseInt(iso.substring(0, 4));
            int m = Integer.parseInt(iso.substring(5, 7));
            int d = Integer.parseInt(iso.substring(8, 10));
            return d + " " + MONTHS[m - 1] + " " + y;
        } catch (RuntimeException e) {
            return iso;
        }
    }

    /** "14:05:00" -> "2:05 pm". */
    public static String time(String hhmmss) {
        if (hhmmss == null || hhmmss.length() < 5) return "";
        try {
            int h = Integer.parseInt(hhmmss.substring(0, 2));
            String mm = hhmmss.substring(3, 5);
            String ampm = h >= 12 ? "pm" : "am";
            int h12 = h % 12 == 0 ? 12 : h % 12;
            return h12 + ":" + mm + " " + ampm;
        } catch (RuntimeException e) {
            return hhmmss;
        }
    }

    public static String statusLabel(String status) {
        if ("present".equals(status)) return "Present";
        if ("absent".equals(status)) return "Absent";
        if ("excused".equals(status)) return "Excused";
        return status == null ? "" : status;
    }

    public static String requestStatusLabel(String status) {
        if ("pending".equals(status)) return "Waiting for review";
        if ("pending_sync".equals(status)) return "Pending sync";
        if ("sync_failed".equals(status)) return "Sync failed";
        if ("approved".equals(status)) return "Approved";
        if ("rejected".equals(status)) return "Rejected";
        return status == null ? "" : status;
    }

    /** "2026-11-01", "2026-11-03" -> "1 Nov 2026 – 3 Nov 2026"; a single day is shown once. */
    public static String dateRange(String from, String to) {
        if (from == null || from.equals(to) || to == null || to.isEmpty()) return date(from);
        return date(from) + " – " + date(to);
    }

    /** Number of days from start to end, both included; 0 if the end is before the start. */
    public static int daysInclusive(int y1, int m1, int d1, int y2, int m2, int d2) {
        java.util.Calendar a = java.util.Calendar.getInstance(java.util.TimeZone.getTimeZone("UTC"));
        java.util.Calendar b = java.util.Calendar.getInstance(java.util.TimeZone.getTimeZone("UTC"));
        a.clear();
        b.clear();
        a.set(y1, m1 - 1, d1);
        b.set(y2, m2 - 1, d2);
        long days = (b.getTimeInMillis() - a.getTimeInMillis()) / 86_400_000L;
        return days < 0 ? 0 : (int) days + 1;
    }

    /** y, m (1-12), d -> "2026-11-03" for the server. */
    public static String isoDate(int y, int m, int d) {
        return String.format(Locale.US, "%04d-%02d-%02d", y, m, d);
    }

    /** Plain-language advice for the student, based on the backend's numbers. */
    public static String advice(Double percent, double threshold, Integer classesNeeded, Integer canMiss, String risk) {
        if (percent == null) return "No classes have been recorded yet.";
        String t = String.format(Locale.US, "%.0f%%", threshold);
        if ("critical".equals(risk)) {
            return "Even attending every remaining class will not bring you to " + t + ". Talk to your class advisor.";
        }
        if (classesNeeded != null && classesNeeded > 0) {
            return "Attend the next " + classesNeeded + (classesNeeded == 1 ? " class" : " classes") + " to reach " + t + ".";
        }
        if (canMiss != null) {
            if (canMiss == 0) return "You are just at " + t + ". Missing the next class will take you below it.";
            return "You can miss " + canMiss + (canMiss == 1 ? " class" : " classes") + " and still stay at or above " + t + ".";
        }
        return "";
    }

    /** Green / Yellow / Red indicator from the server's risk level (grey when there is no data yet). */
    public static String trafficLight(String risk) {
        if ("low".equals(risk)) return "green";
        if ("medium".equals(risk)) return "yellow";
        if ("high".equals(risk) || "critical".equals(risk)) return "red";
        return "grey";
    }

    public static String trafficText(String risk) {
        switch (trafficLight(risk)) {
            case "green": return "Green · on track";
            case "yellow": return "Yellow · close to the limit";
            case "red": return "critical".equals(risk) ? "Red · shortage very likely" : "Red · shortage likely";
            default: return "Grey · not enough classes yet";
        }
    }

    /** "2026-11" -> "Nov 2026". */
    public static String monthLabel(String ym) {
        if (ym == null || ym.length() < 7) return "";
        try {
            int m = Integer.parseInt(ym.substring(5, 7));
            if (m < 1 || m > 12) return ym;
            return MONTHS[m - 1] + " " + ym.substring(0, 4);
        } catch (RuntimeException e) {
            return ym;
        }
    }

    /** "2026-11" -> "Nov". Safe even for unexpected/short inputs. */
    public static String monthShort(String ym) {
        String label = monthLabel(ym);
        return label.length() >= 3 ? label.substring(0, 3) : label;
    }

    /** Subject table badge label derived from backend risk_level and percent vs threshold. */
    public static String subjectStatusLabel(Double percent, double threshold, String risk) {
        if (percent == null) return "No data";
        if ("critical".equals(risk)) return "Critical";
        if ("high".equals(risk) || percent < threshold) return "Shortage";
        if ("medium".equals(risk)) return "Attention";
        return "Good";
    }

    /** Formats an epoch-ms timestamp cleanly for the dashboard sync label (e.g. "Today, 9:30 am"). */
    public static String syncTimestamp(long epochMs) {
        if (epochMs <= 0L) return "Not synced yet";
        java.util.Calendar now = java.util.Calendar.getInstance();
        java.util.Calendar cal = java.util.Calendar.getInstance();
        cal.setTimeInMillis(epochMs);
        int day = cal.get(java.util.Calendar.DAY_OF_MONTH);
        int month = cal.get(java.util.Calendar.MONTH);
        int hour24 = cal.get(java.util.Calendar.HOUR_OF_DAY);
        int min = cal.get(java.util.Calendar.MINUTE);
        String ampm = hour24 >= 12 ? "pm" : "am";
        int h12 = hour24 % 12 == 0 ? 12 : hour24 % 12;
        boolean sameDay = now.get(java.util.Calendar.YEAR) == cal.get(java.util.Calendar.YEAR)
                && now.get(java.util.Calendar.DAY_OF_YEAR) == cal.get(java.util.Calendar.DAY_OF_YEAR);
        if (sameDay) {
            return String.format(Locale.US, "Today, %d:%02d %s", h12, min, ampm);
        }
        return String.format(Locale.US, "%d %s, %d:%02d %s", day, MONTHS[month], h12, min, ampm);
    }

    /**
     * Reads the standard JWT "exp" claim (epoch seconds) locally to enforce session expiration offline.
     * Returns 0 if missing or malformed.
     */
    public static long extractJwtExpSeconds(String jwt) {
        if (jwt == null || jwt.isEmpty()) return 0L;
        try {
            int firstDot = jwt.indexOf('.');
            if (firstDot < 0) return 0L;
            int secondDot = jwt.indexOf('.', firstDot + 1);
            if (secondDot <= firstDot) return 0L;
            String payloadB64 = jwt.substring(firstDot + 1, secondDot);
            String json = new String(decodeBase64Url(payloadB64), java.nio.charset.StandardCharsets.UTF_8);
            java.util.regex.Matcher m = java.util.regex.Pattern.compile("\"exp\"\\s*:\\s*(\\d+)").matcher(json);
            if (m.find()) {
                return Long.parseLong(m.group(1));
            }
        } catch (RuntimeException ignored) {
            return 0L;
        }
        return 0L;
    }

    private static byte[] decodeBase64Url(String input) {
        int[] table = new int[128];
        java.util.Arrays.fill(table, -1);
        for (int i = 0; i < 26; i++) table['A' + i] = i;
        for (int i = 0; i < 26; i++) table['a' + i] = 26 + i;
        for (int i = 0; i < 10; i++) table['0' + i] = 52 + i;
        table['-'] = 62;
        table['_'] = 63;
        table['+'] = 62;
        table['/'] = 63;

        int len = input.length();
        while (len > 0 && input.charAt(len - 1) == '=') len--;
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream((len * 3) / 4);
        int buf = 0, bits = 0;
        for (int i = 0; i < len; i++) {
            char c = input.charAt(i);
            int val = c < 128 ? table[c] : -1;
            if (val < 0) continue;
            buf = (buf << 6) | val;
            bits += 6;
            if (bits >= 8) {
                bits -= 8;
                out.write((buf >> bits) & 0xFF);
            }
        }
        return out.toByteArray();
    }

    /** "2026-11-10T09:05:00" -> "10 Nov, 09:05". */
    public static String dateTime(String iso) {
        if (iso == null || iso.length() < 16) return iso == null ? "" : iso;
        try {
            int month = Integer.parseInt(iso.substring(5, 7));
            int day = Integer.parseInt(iso.substring(8, 10));
            return day + " " + MONTHS[month - 1] + ", " + iso.substring(11, 16);
        } catch (RuntimeException e) {
            return iso;
        }
    }

    /** "Monday" -> "Mon". */
    public static String shortDay(String day) {
        if (day == null || day.length() < 3) return day == null ? "" : day;
        return day.substring(0, 3);
    }

    /** Expected end-of-semester text: baseline, plus the ML prediction when there is one. */
    public static String expected(Double projected, Double ml) {
        if (projected == null && ml == null) return "Not enough classes yet";
        StringBuilder b = new StringBuilder();
        if (projected != null) b.append(percent(projected)).append(" if you keep your current pattern");
        if (ml != null) {
            if (b.length() > 0) b.append("\n");
            b.append(percent(ml)).append(" predicted by the ML model");
        }
        return b.toString();
    }

    public static String riskLabel(String risk) {
        if ("critical".equals(risk)) return "Critical shortage risk";
        if ("high".equals(risk)) return "High shortage risk";
        if ("medium".equals(risk)) return "Watch your attendance";
        if ("low".equals(risk)) return "On track";
        return "Not enough data yet";
    }

    /** Short compact date label ("14 Nov") for chart axes. */
    public static String shortDate(String iso) {
        if (iso == null || iso.length() < 10) return iso == null ? "" : iso;
        try {
            int m = Integer.parseInt(iso.substring(5, 7));
            int d = Integer.parseInt(iso.substring(8, 10));
            return d + " " + MONTHS[m - 1];
        } catch (RuntimeException e) {
            return iso;
        }
    }

    public static final class TrendPoint {
        public final String dateIso;
        public final float percent;
        public final int attended;
        public final int held;

        public TrendPoint(String dateIso, float percent, int attended, int held) {
            this.dateIso = dateIso;
            this.percent = percent;
            this.attended = attended;
            this.held = held;
        }
    }

    /**
     * Computes chronological cumulative attendance percentages from closed class sessions.
     * Excused records are excluded from denominator when countExcusedAsPresent is false
     * (matching default backend rule), or counted in both numerator & denominator otherwise.
     */
    public static java.util.List<TrendPoint> buildCumulativeTrend(
            java.util.List<String> datesAsc,
            java.util.List<String> statusesAsc,
            boolean countExcusedAsPresent) {
        java.util.List<TrendPoint> out = new java.util.ArrayList<>();
        if (datesAsc == null || statusesAsc == null) return out;
        int n = Math.min(datesAsc.size(), statusesAsc.size());
        int attended = 0;
        int held = 0;
        for (int i = 0; i < n; i++) {
            String st = statusesAsc.get(i);
            String dt = datesAsc.get(i);
            if ("present".equals(st)) {
                attended++;
                held++;
            } else if ("absent".equals(st)) {
                held++;
            } else if ("excused".equals(st) && countExcusedAsPresent) {
                attended++;
                held++;
            } else {
                continue;
            }
            float pct = (attended * 100f) / held;
            out.add(new TrendPoint(dt == null ? "" : dt, pct, attended, held));
        }
        return out;
    }
}
