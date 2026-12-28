package com.mitt.attendance;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.DashPathEffect;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.util.AttributeSet;
import android.view.View;

import java.util.Locale;

/**
 * A small bar chart drawn with the Android Canvas (no chart library).
 * One or more series per category; bars are at most 24dp wide with rounded tops and a square baseline,
 * a dashed red line can mark the attendance threshold, and a legend is drawn when there are 2+ series.
 * The same numbers are always shown as text next to the chart, so colour is never the only way to read it.
 */
public class BarChartView extends View {

    private String[] labels = new String[0];
    private float[][] values = new float[0][0];  // [series][category]; NaN = no value
    private int[] colors = new int[0];
    private String[] seriesNames = new String[0];
    private float max = 100f;
    private float threshold = Float.NaN;
    private String unit = "%";

    private final Paint bar = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint grid = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint axisText = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint valueText = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint thresholdLine = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final float dp;

    public BarChartView(Context context) {
        this(context, null);
    }

    public BarChartView(Context context, AttributeSet attrs) {
        super(context, attrs);
        dp = getResources().getDisplayMetrics().density;
        float sp = android.util.TypedValue.applyDimension(android.util.TypedValue.COMPLEX_UNIT_SP, 1f,
                getResources().getDisplayMetrics());
        grid.setColor(context.getColor(R.color.rule));
        grid.setStrokeWidth(dp);
        axisText.setColor(context.getColor(R.color.muted));
        axisText.setTextSize(11 * sp);
        valueText.setColor(context.getColor(R.color.ink));
        valueText.setTextSize(11 * sp);
        valueText.setFakeBoldText(true);
        valueText.setTextAlign(Paint.Align.CENTER);
        thresholdLine.setColor(context.getColor(R.color.margin_red));
        thresholdLine.setStrokeWidth(1.5f * dp);
        thresholdLine.setStyle(Paint.Style.STROKE);
        thresholdLine.setPathEffect(new DashPathEffect(new float[]{6 * dp, 5 * dp}, 0));
    }

    /** values[series][category]; use Float.NaN for a missing value. max <= 0 picks a scale automatically. */
    public void setData(String[] labels, float[][] values, int[] colors, String[] seriesNames, float max,
                        float threshold, String unit) {
        this.labels = labels;
        this.values = values;
        this.colors = colors;
        this.seriesNames = seriesNames;
        this.threshold = threshold;
        this.unit = unit;
        float top = 1f;
        for (float[] s : values) for (float v : s) if (!Float.isNaN(v)) top = Math.max(top, v);
        this.max = max > 0 ? max : niceMax(top);
        StringBuilder d = new StringBuilder();
        for (int c = 0; c < labels.length; c++) {
            d.append(labels[c]).append(": ");
            for (int s = 0; s < values.length; s++) {
                if (s > 0) d.append(", ");
                if (seriesNames.length > 1) d.append(seriesNames[s]).append(' ');
                d.append(fmt(values[s][c]));
            }
            d.append(". ");
        }
        setContentDescription(d.toString());
        requestLayout();
        invalidate();
    }

    static float niceMax(float v) {
        if (v <= 5) return 5;
        double p = Math.pow(10, Math.floor(Math.log10(v)));
        for (double m : new double[]{1, 2, 2.5, 5, 10}) if (m * p >= v) return (float) (m * p);
        return v;
    }

    private String fmt(float v) {
        if (Float.isNaN(v)) return "–";
        return (v == Math.rint(v) ? String.format(Locale.US, "%d", (int) v) : String.format(Locale.US, "%.1f", v)) + unit;
    }

    @Override
    protected void onMeasure(int widthSpec, int heightSpec) {
        int w = MeasureSpec.getSize(widthSpec);
        int legendRows = seriesNames.length > 1 ? 1 : 0;
        int h = (int) ((200 + legendRows * 22) * dp);
        setMeasuredDimension(w, h);
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        if (labels.length == 0) return;
        float w = getWidth();
        float top = 16 * dp;
        if (seriesNames.length > 1) {  // legend
            float x = 0;
            for (int s = 0; s < seriesNames.length; s++) {
                bar.setColor(colors[s]);
                canvas.drawRoundRect(new RectF(x, 4 * dp, x + 10 * dp, 14 * dp), 2 * dp, 2 * dp, bar);
                canvas.drawText(seriesNames[s], x + 14 * dp, 13 * dp, axisText);
                x += 14 * dp + axisText.measureText(seriesNames[s]) + 16 * dp;
            }
            top += 22 * dp;
        }
        float left = 34 * dp;
        float bottom = getHeight() - 22 * dp;
        float plotH = bottom - top;
        float plotW = w - left - 4 * dp;

        axisText.setTextAlign(Paint.Align.RIGHT);
        for (int i = 0; i <= 4; i++) {
            float v = max * i / 4f;
            float y = bottom - plotH * i / 4f;
            canvas.drawLine(left, y, w, y, grid);
            canvas.drawText(fmt(v), left - 4 * dp, y + 4 * dp, axisText);
        }

        int n = labels.length;
        int k = values.length;
        float band = plotW / n;
        float barW = Math.max(4 * dp, Math.min(24 * dp, (band * 0.72f - (k - 1) * 2 * dp) / k));
        float groupW = k * barW + (k - 1) * 2 * dp;
        boolean showValues = k == 1 && n <= 8;
        axisText.setTextAlign(Paint.Align.CENTER);
        for (int c = 0; c < n; c++) {
            float x0 = left + band * c + (band - groupW) / 2;
            for (int s = 0; s < k; s++) {
                float v = values[s][c];
                if (Float.isNaN(v)) continue;
                float h = plotH * Math.min(v, max) / max;
                float x = x0 + s * (barW + 2 * dp);
                bar.setColor(colors[s]);
                if (h > 0) canvas.drawPath(column(x, bottom - h, barW, h), bar);
                if (showValues) canvas.drawText(fmt(v), x + barW / 2, bottom - h - 4 * dp, valueText);
            }
            String label = labels[c];
            float maxLabel = band - 2 * dp;
            while (label.length() > 2 && axisText.measureText(label) > maxLabel) label = label.substring(0, label.length() - 1);
            canvas.drawText(label, left + band * (c + 0.5f), getHeight() - 6 * dp, axisText);
        }
        if (!Float.isNaN(threshold) && threshold <= max) {
            float y = bottom - plotH * threshold / max;
            Path p = new Path();
            p.moveTo(left, y);
            p.lineTo(w, y);
            canvas.drawPath(p, thresholdLine);
        }
        canvas.drawLine(left, bottom, w, bottom, grid);
    }

    private Path column(float x, float y, float w, float h) {
        float r = Math.min(4 * dp, Math.min(h, w / 2));
        Path p = new Path();
        p.moveTo(x, y + h);
        p.lineTo(x, y + r);
        p.quadTo(x, y, x + r, y);
        p.lineTo(x + w - r, y);
        p.quadTo(x + w, y, x + w, y + r);
        p.lineTo(x + w, y + h);
        p.close();
        return p;
    }
}
