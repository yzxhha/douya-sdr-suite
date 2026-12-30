/* -*- coding: utf-8 -*-
 * douya-sdr-suite C 语言 DSP 核心实现
 * 纯 C99，无第三方依赖，可被 gcc/NDK/MSVC 直接编译。
 */
#include "dsp_core.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

#define DOUYA_PI 3.14159265358979323846

static int is_pow2(int n) { return (n > 0) && ((n & (n - 1)) == 0); }

int douya_next_pow2(int n)
{
    int p = 1;
    if (n <= 0 || n > (1 << 20)) return 0;
    while (p < n) p <<= 1;
    return p;
}

douya_fft_t *douya_fft_create(int n)
{
    int i, j, bits = 0;
    douya_fft_t *f;
    if (!is_pow2(n) || n < 2) return NULL;
    f = (douya_fft_t *)calloc(1, sizeof(douya_fft_t));
    if (!f) return NULL;
    f->n = n;
    f->bitrev = (int *)calloc((size_t)n, sizeof(int));
    f->tw_re = (double *)calloc((size_t)(n / 2), sizeof(double));
    f->tw_im = (double *)calloc((size_t)(n / 2), sizeof(double));
    if (!f->bitrev || !f->tw_re || !f->tw_im) {
        douya_fft_destroy(f);
        return NULL;
    }
    while ((1 << bits) < n) bits++;
    for (i = 0; i < n; i++) {
        int r = 0, v = i;
        for (j = 0; j < bits; j++) {
            r = (r << 1) | (v & 1);
            v >>= 1;
        }
        f->bitrev[i] = r;
    }
    for (i = 0; i < n / 2; i++) {
        double ang = -2.0 * DOUYA_PI * (double)i / (double)n;
        f->tw_re[i] = cos(ang);
        f->tw_im[i] = sin(ang);
    }
    return f;
}

void douya_fft_destroy(douya_fft_t *f)
{
    if (!f) return;
    free(f->bitrev);
    free(f->tw_re);
    free(f->tw_im);
    free(f);
}

static void fft_swap(double *a, double *b)
{
    double t = *a;
    *a = *b;
    *b = t;
}

int douya_fft_exec(douya_fft_t *f, double *re, double *im, int inverse)
{
    int n, i, len;
    if (!f || !re || !im) return -1;
    n = f->n;
    for (i = 0; i < n; i++) {
        int r = f->bitrev[i];
        if (r > i) {
            fft_swap(&re[i], &re[r]);
            fft_swap(&im[i], &im[r]);
        }
    }
    for (len = 2; len <= n; len <<= 1) {
        int half = len >> 1;
        int step = n / len;
        for (i = 0; i < n; i += len) {
            int k;
            for (k = 0; k < half; k++) {
                int idx = k * step;
                double wr = f->tw_re[idx];
                double wi = inverse ? -f->tw_im[idx] : f->tw_im[idx];
                double xr = re[i + k + half], xi = im[i + k + half];
                double tr = xr * wr - xi * wi;
                double ti = xr * wi + xi * wr;
                re[i + k + half] = re[i + k] - tr;
                im[i + k + half] = im[i + k] - ti;
                re[i + k] += tr;
                im[i + k] += ti;
            }
        }
    }
    if (inverse) {
        for (i = 0; i < n; i++) {
            re[i] /= (double)n;
            im[i] /= (double)n;
        }
    }
    return 0;
}

void douya_window(double *out, int len, int type)
{
    int i;
    if (!out || len <= 0) return;
    for (i = 0; i < len; i++) {
        double x = (double)i / (double)(len > 1 ? len - 1 : 1);
        switch (type) {
        case DOUYA_WIN_HANN:
            out[i] = 0.5 - 0.5 * cos(2.0 * DOUYA_PI * x);
            break;
        case DOUYA_WIN_HAMMING:
            out[i] = 0.54 - 0.46 * cos(2.0 * DOUYA_PI * x);
            break;
        case DOUYA_WIN_BLACKMAN:
            out[i] = 0.42 - 0.5 * cos(2.0 * DOUYA_PI * x) +
                     0.08 * cos(4.0 * DOUYA_PI * x);
            break;
        default:
            out[i] = 1.0;
            break;
        }
    }
}

int douya_spectrum_db(const double *i, const double *q, double *out_db,
                      int n, int window, double ref_db)
{
    douya_fft_t *f;
    double *re, *im, *w;
    double wsum = 0.0;
    int k, rc = 0;
    if (!i || !q || !out_db || !is_pow2(n) || n < 2) return -1;
    re = (double *)malloc(sizeof(double) * (size_t)n);
    im = (double *)malloc(sizeof(double) * (size_t)n);
    w = (double *)malloc(sizeof(double) * (size_t)n);
    if (!re || !im || !w) {
        free(re); free(im); free(w);
        return -2;
    }
    douya_window(w, n, window);
    for (k = 0; k < n; k++) wsum += w[k];
    if (wsum < 1e-12) wsum = (double)n;
    for (k = 0; k < n; k++) {
        re[k] = i[k] * w[k];
        im[k] = q[k] * w[k];
    }
    f = douya_fft_create(n);
    if (!f) {
        free(re); free(im); free(w);
        return -3;
    }
    rc = douya_fft_exec(f, re, im, 0);
    douya_fft_destroy(f);
    if (rc != 0) {
        free(re); free(im); free(w);
        return rc;
    }
    /* fftshift 输出：低半区放负频率 */
    for (k = 0; k < n; k++) {
        int src = (k + n / 2) % n;
        double mag = sqrt(re[src] * re[src] + im[src] * im[src]);
        mag = mag / wsum;
        if (mag < 1e-12) mag = 1e-12;
        out_db[k] = 20.0 * log10(mag) + ref_db;
    }
    free(re); free(im); free(w);
    return 0;
}

douya_fir_t *douya_fir_create(const double *coef, int taps)
{
    douya_fir_t *f;
    if (!coef || taps <= 0) return NULL;
    f = (douya_fir_t *)calloc(1, sizeof(douya_fir_t));
    if (!f) return NULL;
    f->coef = (double *)calloc((size_t)taps, sizeof(double));
    f->buf = (double *)calloc((size_t)taps, sizeof(double));
    if (!f->coef || !f->buf) {
        douya_fir_destroy(f);
        return NULL;
    }
    memcpy(f->coef, coef, sizeof(double) * (size_t)taps);
    f->taps = taps;
    f->pos = 0;
    return f;
}

void douya_fir_destroy(douya_fir_t *f)
{
    if (!f) return;
    free(f->coef);
    free(f->buf);
    free(f);
}

void douya_fir_reset(douya_fir_t *f)
{
    if (!f || !f->buf) return;
    memset(f->buf, 0, sizeof(double) * (size_t)f->taps);
    f->pos = 0;
}

double douya_fir_process(douya_fir_t *f, double x)
{
    double acc = 0.0;
    int k;
    if (!f) return x;
    f->buf[f->pos] = x;
    for (k = 0; k < f->taps; k++) {
        int idx = f->pos - k;
        if (idx < 0) idx += f->taps;
        acc += f->coef[k] * f->buf[idx];
    }
    f->pos = (f->pos + 1) % f->taps;
    return acc;
}

void douya_quadrature_demod(const double *i, const double *q, double *out, int n)
{
    int k;
    if (!i || !q || !out || n <= 0) return;
    out[0] = 0.0;
    for (k = 1; k < n; k++) {
        double dr = i[k] * i[k - 1] + q[k] * q[k - 1];
        double di = q[k] * i[k - 1] - i[k] * q[k - 1];
        out[k] = atan2(di, dr) / DOUYA_PI;
    }
}

void douya_envelope(const double *i, const double *q, double *out, int n)
{
    int k;
    if (!i || !q || !out || n <= 0) return;
    for (k = 0; k < n; k++) out[k] = sqrt(i[k] * i[k] + q[k] * q[k]);
}

void douya_mag_db(const double *i, const double *q, double *out, int n)
{
    int k;
    if (!i || !q || !out || n <= 0) return;
    for (k = 0; k < n; k++) {
        double m = sqrt(i[k] * i[k] + q[k] * q[k]);
        out[k] = (m < 1e-12) ? -240.0 : 20.0 * log10(m);
    }
}

void douya_agc_init(douya_agc_t *a, double attack, double decay, double target)
{
    if (!a) return;
    a->attack = (attack > 0.0 && attack <= 1.0) ? attack : 0.02;
    a->decay = (decay > 0.0 && decay <= 1.0) ? decay : 0.2;
    a->target = (target > 0.0) ? target : 1.0;
    a->gain = 1.0;
    a->min_gain = 0.01;
    a->max_gain = 100.0;
}

double douya_agc_process(douya_agc_t *a, double x)
{
    double env, err;
    if (!a) return x;
    env = fabs(x);
    if (env < 1e-9) env = 1e-9;
    err = a->target - env;
    if (err < 0.0) a->gain += a->attack * err * 0.5;
    else a->gain += a->decay * err * 0.5;
    if (a->gain < a->min_gain) a->gain = a->min_gain;
    if (a->gain > a->max_gain) a->gain = a->max_gain;
    return x * a->gain;
}

const char *douya_version(void) { return "1.0.0"; }
