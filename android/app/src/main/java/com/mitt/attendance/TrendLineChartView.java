package com.mitt.attendance;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.DashPathEffect;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Shader;
import android.util.AttributeSet;
import android.view.View;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Clean Canvas line chart showing real cumulative attendance progression over time.
 * Displays an explicit empty-state message whenever fewer than 2 closed classes exist,
 * avoiding any fabricated trend lines.
 */
public class TrendLineChartView extends View {

    private final List<Format.TrendPoint> points = new ArrayList<>();
    private float threshold = 75f;
    private String emptyMessage = "Not enough attendance history yet to chart a trend.";

    private final Paint gridPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint axisLabelPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint thresholdPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint linePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint dotPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint dotBorderPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint emptyPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

    public TrendLineChartView(Context context) {
        this(context, null);
    }

    public TrendLineChartView(Context context, AttributeSet attrs) {
        super(context, attrs);
        float dp = getResources().getDisplayMetrics().density;
        float sp = getResources().getDisplayMetrics().scaledDensity;

        gridPaint.setColor(context.getColor(R.color.rule));
        gridPaint.setStrokeWidth(1f * dp);

        axisLabelPaint.setColor(context.getColor(R.color.muted));
        axisLabelPaint.setTextSize(10.5f * sp);

        thresholdPaint.setColor(context.getColor(R.color.amber));
        thresholdPaint.setStrokeWidth(1.5f * dp);
        thresholdPaint.setPathEffect(new DashPathEffect(new float[]{6 * dp, 5 * dp}, 0));

        linePaint.setColor(context.getColor(R.color.present));
        linePaint.setStyle(Paint.Style.STROKE);
        linePaint.setStrokeWidth(2.6f * dp);
        linePaint.setStrokeCap(Paint.Cap.ROUND);
        linePaint.setStrokeJoin(Paint.Join.ROUND);

        dotPaint.setStyle(Paint.Style.FILL);
        dotBorderPaint.setColor(context.getColor(R.color.surface));
        dotBorderPaint.setStyle(Paint.Style.FILL);

        emptyPaint.setColor(context.getColor(R.color.muted));
        emptyPaint.setTextSize(13 * sp);
        emptyPaint.setTextAlign(Paint.Align.CENTER);
    }

    public void setData(List<Format.TrendPoint> trendPoints, double thresholdPercent, String emptyMsg) {
        points.clear();
        if (trendPoints != null) {
            points.addAll(trendPoints);
        }
        threshold = (float) Math.max(0, Math.min(100, thresholdPercent));
        if (emptyMsg != null && !emptyMsg.isEmpty()) {
            emptyMessage = emptyMsg;
        }
        setContentDescription("Attendance progression line chart across " + points.size() + " sessions");
        requestLayout();
        invalidate();
    }

    @Override
    protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
        int w = MeasureSpec.getSize(widthMeasureSpec);
        float dp = getResources().getDisplayMetrics().density;
        int h = points.size() < 2 ? Math.round(92 * dp) : Math.round(188 * dp);
        setMeasuredDimension(w, resolveSize(h, heightMeasureSpec));
    }

    @Override
    protected void onDraw(Canvas c) {
        super.onDraw(c);
        float dp = getResources().getDisplayMetrics().density;
        float w = getWidth();
        float h = getHeight();

        if (points.size() < 2) {
            c.drawText(emptyMessage, w / 2f, h / 2f + 4 * dp, emptyPaint);
            return;
        }

        float left = 36 * dp;
        float right = w - 12 * dp;
        float top = 14 * dp;
        float bottom = h - 26 * dp;
        float chartW = Math.max(10f, right - left);
        float chartH = Math.max(10f, bottom - top);

        // Grid lines at 0%, 50%, 100%
        int[] refs = {0, 50, 100};
        for (int r : refs) {
            float y = bottom - (r / 100f) * chartH;
            c.drawLine(left, y, right, y, gridPaint);
            String label = r + "%";
            float lw = axisLabelPaint.measureText(label);
            c.drawText(label, left - lw - 6 * dp, y + 3.5f * dp, axisLabelPaint);
        }

        // Threshold dashed line
        float thrY = bottom - (threshold / 100f) * chartH;
        c.drawLine(left, thrY, right, thrY, thresholdPaint);
        axisLabelPaint.setColor(getContext().getColor(R.color.amber));
        String thrText = String.format(Locale.US, "%.0f%%", threshold);
        c.drawText(thrText, right - axisLabelPaint.measureText(thrText), thrY - 4 * dp, axisLabelPaint);
        axisLabelPaint.setColor(getContext().getColor(R.color.muted));

        // Plot line and soft gradient fill
        Path linePath = new Path();
        Path fillPath = new Path();
        int n = points.size();
        float[] xs = new float[n];
        float[] ys = new float[n];
        for (int i = 0; i < n; i++) {
            float frac = n == 1 ? 0f : i / (float) (n - 1);
            float pct = Math.max(0f, Math.min(100f, points.get(i).percent));
            xs[i] = left + frac * chartW;
            ys[i] = bottom - (pct / 100f) * chartH;
            if (i == 0) {
                linePath.moveTo(xs[i], ys[i]);
                fillPath.moveTo(xs[i], bottom);
                fillPath.lineTo(xs[i], ys[i]);
            } else {
                linePath.lineTo(xs[i], ys[i]);
                fillPath.lineTo(xs[i], ys[i]);
            }
        }
        fillPath.lineTo(xs[n - 1], bottom);
        fillPath.close();

        int tealColor = getContext().getColor(R.color.present);
        int topAlpha = (0x38 << 24) | (tealColor & 0x00FFFFFF);
        int bottomAlpha = (0x04 << 24) | (tealColor & 0x00FFFFFF);
        fillPaint.setShader(new LinearGradient(0, top, 0, bottom, topAlpha, bottomAlpha, Shader.TileMode.CLAMP));
        c.drawPath(fillPath, fillPaint);
        c.drawPath(linePath, linePaint);

        // Points: highlight key points cleanly (avoid overcrowding if many sessions)
        int step = Math.max(1, n / 12);
        for (int i = 0; i < n; i++) {
            if (i != 0 && i != n - 1 && i % step != 0) continue;
            float rOuter = (i == n - 1) ? 5f * dp : 3.6f * dp;
            float rInner = (i == n - 1) ? 3.2f * dp : 2.3f * dp;
            c.drawCircle(xs[i], ys[i], rOuter, dotBorderPaint);
            dotPaint.setColor(points.get(i).percent < threshold
                    ? getContext().getColor(R.color.margin_red)
                    : getContext().getColor(R.color.present));
            c.drawCircle(xs[i], ys[i], rInner, dotPaint);
        }

        // X-axis date labels (start, middle, end)
        String firstDate = Format.shortDate(points.get(0).dateIso);
        String lastDate = Format.shortDate(points.get(n - 1).dateIso);
        c.drawText(firstDate, left, h - 6 * dp, axisLabelPaint);
        if (n >= 4) {
            String midDate = Format.shortDate(points.get(n / 2).dateIso);
            float mw = axisLabelPaint.measureText(midDate);
            float midX = left + chartW / 2f - mw / 2f;
            if (midX > left + axisLabelPaint.measureText(firstDate) + 8 * dp
                    && midX + mw < right - axisLabelPaint.measureText(lastDate) - 8 * dp) {
                c.drawText(midDate, midX, h - 6 * dp, axisLabelPaint);
            }
        }
        float lw = axisLabelPaint.measureText(lastDate);
        c.drawText(lastDate, right - lw, h - 6 * dp, axisLabelPaint);
    }
}
