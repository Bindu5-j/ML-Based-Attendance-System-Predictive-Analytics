package com.mitt.attendance;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/** Runs on the PC (no phone needed): Android Studio > right-click this file > Run 'FormatTest'. */
public class FormatTest {

    @Test
    public void serverUrlIsNormalised() {
        assertEquals("http://192.168.1.20:8000", Format.normalizeServerUrl(" 192.168.1.20:8000/ "));
        assertEquals("http://10.0.2.2:8000", Format.normalizeServerUrl("http://10.0.2.2:8000/api/"));
        assertEquals("https://college.example", Format.normalizeServerUrl("https://college.example"));
    }

    @Test
    public void percentAndDates() {
        assertEquals("82.5%", Format.percent(82.456));
        assertEquals("–", Format.percent(null));
        assertEquals("22 Oct 2026", Format.date("2026-10-22"));
        assertEquals("2:05 pm", Format.time("14:05:00"));
        assertEquals("12:00 am", Format.time("00:00:00"));
    }

    @Test
    public void trafficLights() {
        assertEquals("green", Format.trafficLight("low"));
        assertEquals("yellow", Format.trafficLight("medium"));
        assertEquals("red", Format.trafficLight("high"));
        assertEquals("red", Format.trafficLight("critical"));
        assertEquals("grey", Format.trafficLight("unknown"));
        assertEquals("grey", Format.trafficLight(null));
        assertEquals("Red · shortage very likely", Format.trafficText("critical"));
        assertEquals("Green · on track", Format.trafficText("low"));
    }

    @Test
    public void historyLabels() {
        assertEquals("Nov 2026", Format.monthLabel("2026-11"));
        assertEquals("Jan 2027", Format.monthLabel("2027-01"));
        assertEquals("", Format.monthLabel(null));
        assertEquals("10 Nov, 09:05", Format.dateTime("2026-11-10T09:05:00"));
        assertEquals("Mon", Format.shortDay("Monday"));
    }

    @Test
    public void expectedText() {
        assertEquals("Not enough classes yet", Format.expected(null, null));
        assertEquals("78.5% if you keep your current pattern", Format.expected(78.5, null));
        assertEquals("78.5% if you keep your current pattern\n71.0% predicted by the ML model", Format.expected(78.5, 71.0));
    }

    @Test
    public void chartScale() {
        assertEquals(5f, BarChartView.niceMax(3f), 0f);
        assertEquals(20f, BarChartView.niceMax(17f), 0f);
        assertEquals(250f, BarChartView.niceMax(230f), 0f);
    }

    @Test
    public void leaveDates() {
        assertEquals("1 Nov 2026 – 3 Nov 2026", Format.dateRange("2026-11-01", "2026-11-03"));
        assertEquals("1 Nov 2026", Format.dateRange("2026-11-01", "2026-11-01"));
        assertEquals("2026-03-07", Format.isoDate(2026, 3, 7));
        assertEquals(3, Format.daysInclusive(2026, 11, 1, 2026, 11, 3));
        assertEquals(2, Format.daysInclusive(2026, 12, 31, 2027, 1, 1));
        assertEquals(1, Format.daysInclusive(2026, 3, 29, 2026, 3, 29));
        assertEquals(0, Format.daysInclusive(2026, 11, 3, 2026, 11, 1));
    }

    @Test
    public void adviceMatchesBackendNumbers() {
        assertEquals("Attend the next 14 classes to reach 75%.", Format.advice(63.3, 75, 14, null, "high"));
        assertEquals("You can miss 6 classes and still stay at or above 75%.", Format.advice(90.0, 75, null, 6, "low"));
        assertTrue(Format.advice(10.0, 75, 50, null, "critical").startsWith("Even attending"));
        assertEquals("No classes have been recorded yet.", Format.advice(null, 75, null, null, "unknown"));
    }

    @Test
    public void passwordRuleMatchesServer() {
        assertTrue(ChangePasswordActivity.isStrong("Student@123"));
        assertFalse(ChangePasswordActivity.isStrong("password"));
        assertFalse(ChangePasswordActivity.isStrong("12345678"));
        assertFalse(ChangePasswordActivity.isStrong("ab1"));
    }

    @Test
    public void monthShortAndSubjectStatus() {
        assertEquals("Nov", Format.monthShort("2026-11"));
        assertEquals("", Format.monthShort(null));
        assertEquals("", Format.monthShort("x"));
        assertEquals("Good", Format.subjectStatusLabel(85.0, 75, "low"));
        assertEquals("Attention", Format.subjectStatusLabel(76.0, 75, "medium"));
        assertEquals("Shortage", Format.subjectStatusLabel(70.0, 75, "high"));
        assertEquals("Critical", Format.subjectStatusLabel(40.0, 75, "critical"));
        assertEquals("No data", Format.subjectStatusLabel(null, 75, "unknown"));
    }

    @Test
    public void jwtExpAndSyncTimestamp() {
        // Header + Payload {"sub":"1","exp":1893456000} + Sig
        String payload = "eyJzdWIiOiIxIiwiZXhwIjoxODkzNDU2MDAwfQ";
        String token = "eyJhbGciOiJIUzI1NiJ9." + payload + ".sig";
        assertEquals(1893456000L, Format.extractJwtExpSeconds(token));
        assertEquals(0L, Format.extractJwtExpSeconds("not-a-jwt"));
        assertEquals(0L, Format.extractJwtExpSeconds(null));

        assertEquals("Not synced yet", Format.syncTimestamp(0L));
        String formatted = Format.syncTimestamp(1735732800000L);
        assertTrue(formatted.contains(", ") && (formatted.endsWith("am") || formatted.endsWith("pm")));
        String todayFmt = Format.syncTimestamp(System.currentTimeMillis());
        assertTrue(todayFmt.startsWith("Today, ") && (todayFmt.endsWith("am") || todayFmt.endsWith("pm")));

        assertEquals("Pending sync", Format.requestStatusLabel("pending_sync"));
        assertEquals("Sync failed", Format.requestStatusLabel("sync_failed"));
        assertEquals("Waiting for review", Format.requestStatusLabel("pending"));
    }

    @Test
    public void cumulativeTrendAndShortDate() {
        assertEquals("14 Nov", Format.shortDate("2026-11-14"));

        java.util.List<String> dates = java.util.Arrays.asList("2026-11-01", "2026-11-02", "2026-11-03", "2026-11-04");
        java.util.List<String> statuses = java.util.Arrays.asList("present", "excused", "absent", "present");

        // Excused excluded (default): P(1/1=100%), excused skipped, A(1/2=50%), P(2/3=66.67%)
        java.util.List<Format.TrendPoint> excl = Format.buildCumulativeTrend(dates, statuses, false);
        assertEquals(3, excl.size());
        assertEquals(100f, excl.get(0).percent, 0.01f);
        assertEquals(50f, excl.get(1).percent, 0.01f);
        assertEquals(66.67f, excl.get(2).percent, 0.05f);

        // Excused counted as present: P(100%), E(100%), A(2/3=66.67%), P(3/4=75%)
        java.util.List<Format.TrendPoint> incl = Format.buildCumulativeTrend(dates, statuses, true);
        assertEquals(4, incl.size());
        assertEquals(100f, incl.get(1).percent, 0.01f);
        assertEquals(75f, incl.get(3).percent, 0.01f);
    }
}
