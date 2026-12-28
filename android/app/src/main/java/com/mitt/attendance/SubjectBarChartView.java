package com.mitt.attendance;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.DashPathEffect;
import android.graphics.Paint;
import android.graphics.RectF;
import android.text.TextPaint;
import android.text.TextUtils;
import android.util.AttributeSet;
import android.view.MotionEvent;
import android.view.View;

import com.mitt.attendance.data.local.SubjectAttendanceEntity;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Clean Material 3 horizontal bar chart comparing every subject's attendance percentage against the
 * required threshold, with green/amber/red coding and tap-to-open subject detail support.
 */
public class SubjectBarChartView extends View {

    public interface OnSubjectClickListener {
        void onSubjectClick(SubjectAttendanceEntity subject);
    }

    private final List<SubjectAttendanceEntity> subjects = new ArrayList<>();
    private final List<RectF> rowHitBoxes = new ArrayList<>();
    private float threshold = 75f;
    private OnSubjectClickListener listener;

    private final TextPaint titlePaint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
    private final TextPaint valuePaint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
    private final TextPaint legendPaint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
    private final Paint trackPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint barPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint thresholdPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

    private float headerHeight, rowHeight, rowSpacing, barHeight, radius;

    public SubjectBarChartView(Context context) {
        this(context, null);
    }

    public SubjectBarChartView(Context context, AttributeSet attrs) {
        super(context, attrs);
        float dp = getResources().getDisplayMetrics().density;
        float sp = getResources().getDisplayMetrics().scaledDensity;

        headerHeight = 28 * dp;
        rowHeight = 50 * dp;
        rowSpacing = 8 * dp;
        barHeight = 12 * dp;
        radius = 6 * dp;

        titlePaint.setColor(context.getColor(R.color.ink));
        titlePaint.setTextSize(13 * sp);
        titlePaint.setFakeBoldText(true);

        valuePaint.setColor(context.getColor(R.color.ink));
        valuePaint.setTextSize(12.5f * sp);
        valuePaint.setFakeBoldText(true);

        legendPaint.setColor(context.getColor(R.color.muted));
        legendPaint.setTextSize(11.5f * sp);

        trackPaint.setColor(context.getColor(R.color.skeleton));

        thresholdPaint.setColor(context.getColor(R.color.amber));
        thresholdPaint.setStrokeWidth(1.5f * dp);
        thresholdPaint.setPathEffect(new DashPathEffect(new float[]{6 * dp, 5 * dp}, 0));
    }

    public void setOnSubjectClickListener(OnSubjectClickListener listener) {
        this.listener = listener;
    }

    public void setSubjects(List<SubjectAttendanceEntity> list, double thresholdPercent) {
        subjects.clear();
        if (list != null) {
            subjects.addAll(list);
        }
        threshold = (float) Math.max(1.0, Math.min(100.0, thresholdPercent));
        setContentDescription("Subject-wise attendance comparison bar chart across " + subjects.size() + " subjects");
        requestLayout();
        invalidate();
    }

    @Override
    protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
        int w = MeasureSpec.getSize(widthMeasureSpec);
        float dp = getResources().getDisplayMetrics().density;
        int desiredH;
        if (subjects.isEmpty()) {
            desiredH = Math.round(48 * dp);
        } else {
            desiredH = Math.round(headerHeight + subjects.size() * rowHeight
                    + Math.max(0, subjects.size() - 1) * rowSpacing + 6 * dp);
        }
        setMeasuredDimension(w, resolveSize(desiredH, heightMeasureSpec));
    }

    @Override
    protected void onDraw(Canvas c) {
        super.onDraw(c);
        rowHitBoxes.clear();
        if (subjects.isEmpty()) return;

        float dp = getResources().getDisplayMetrics().density;
        float w = getWidth();
        float padX = 2 * dp;
        float chartRight = w - padX;

        // Top legend: Required threshold + color key
        String thrLabel = String.format(Locale.US, "Target: %.0f%%", threshold);
        c.drawText(thrLabel, padX, 16 * dp, legendPaint);

        float dotR = 4 * dp;
        float cx = chartRight;
        String[] keys = {"Shortage", "Attention", "Good"};
        int[] cols = {R.color.risk_red, R.color.risk_yellow, R.color.risk_green};
        for (int i = 0; i < keys.length; i++) {
            float tw = legendPaint.measureText(keys[i]);
            cx -= tw;
            c.drawText(keys[i], cx, 16 * dp, legendPaint);
            cx -= dotR * 2.4f;
            barPaint.setColor(getContext().getColor(cols[i]));
            c.drawCircle(cx + dotR, 12 * dp, dotR, barPaint);
            cx -= 10 * dp;
        }

        float topY = headerHeight;
        for (int i = 0; i < subjects.size(); i++) {
            SubjectAttendanceEntity s = subjects.get(i);
            float rowTop = topY + i * (rowHeight + rowSpacing);
            float rowBottom = rowTop + rowHeight;
            rowHitBoxes.add(new RectF(0, rowTop, w, rowBottom));

            String pctStr = Format.percent(s.percent);
            String countStr = s.held > 0 ? String.format(Locale.US, " (%d/%d)", s.attended, s.held) : " (0/0)";
            String rightText = pctStr + countStr;
            float rightW = valuePaint.measureText(rightText);

            String rawTitle = (s.code == null ? "" : s.code) + " · " + (s.name == null ? "" : s.name);
            float maxTitleW = Math.max(40 * dp, chartRight - padX - rightW - 10 * dp);
            CharSequence ellipsized = TextUtils.ellipsize(rawTitle, titlePaint, maxTitleW, TextUtils.TruncateAt.END);

            float textY = rowTop + 17 * dp;
            c.drawText(ellipsized, 0, ellipsized.length(), padX, textY, titlePaint);

            int barColor = resolveBarColor(s.percent, s.riskLevel);
            valuePaint.setColor(s.percent == null ? getContext().getColor(R.color.muted) : barColor);
            c.drawText(rightText, chartRight - rightW, textY, valuePaint);

            float trackTop = rowTop + 26 * dp;
            float trackBottom = trackTop + barHeight;
            RectF trackRect = new RectF(padX, trackTop, chartRight, trackBottom);
            c.drawRoundRect(trackRect, radius, radius, trackPaint);

            if (s.percent != null && !s.percent.isNaN()) {
                float ratio = (float) Math.max(0.0, Math.min(100.0, s.percent)) / 100f;
                float fillRight = padX + (chartRight - padX) * ratio;
                if (fillRight > padX + 2 * dp) {
                    barPaint.setColor(barColor);
                    c.drawRoundRect(new RectF(padX, trackTop, Math.max(fillRight, padX + barHeight), trackBottom),
                            radius, radius, barPaint);
                }
            }

            float thrX = padX + (chartRight - padX) * (threshold / 100f);
            c.drawLine(thrX, trackTop - 3 * dp, thrX, trackBottom + 3 * dp, thresholdPaint);
        }
    }

    private int resolveBarColor(Double pct, String risk) {
        if (pct == null || pct.isNaN()) return getContext().getColor(R.color.risk_grey);
        if ("critical".equals(risk) || "high".equals(risk) || pct < threshold) {
            return getContext().getColor(R.color.risk_red);
        }
        if ("medium".equals(risk)) {
            return getContext().getColor(R.color.risk_yellow);
        }
        return getContext().getColor(R.color.risk_green);
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        if (event.getAction() == MotionEvent.ACTION_UP && listener != null) {
            float x = event.getX();
            float y = event.getY();
            for (int i = 0; i < rowHitBoxes.size() && i < subjects.size(); i++) {
                if (rowHitBoxes.get(i).contains(x, y)) {
                    performClick();
                    listener.onSubjectClick(subjects.get(i));
                    return true;
                }
            }
        }
        return event.getAction() == MotionEvent.ACTION_DOWN || super.onTouchEvent(event);
    }

    @Override
    public boolean performClick() {
        return super.performClick();
    }
}
