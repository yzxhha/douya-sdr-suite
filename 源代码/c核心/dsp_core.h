/* -*- coding: utf-8 -*-
 * douya-sdr-suite C 语言 DSP 核心（头文件）
 * 该库同时被 Windows 桌面版（通过 ctypes）与安卓版（通过 JNI）调用。
 * 所有函数线程安全的前提：每个线程使用各自的实例对象。
 */
#ifndef DOUYA_DSP_CORE_H
#define DOUYA_DSP_CORE_H

#ifdef __cplusplus
extern "C" {
#endif

/* 窗函数类型 */
enum {
    DOUYA_WIN_RECT = 0,
    DOUYA_WIN_HANN = 1,
    DOUYA_WIN_HAMMING = 2,
    DOUYA_WIN_BLACKMAN = 3
};

/* 复数 FFT 的实例（radix-2 迭代实现，长度必须是 2 的幂） */
typedef struct {
    int n;              /* FFT 长度 */
    int *bitrev;        /* 位反转置换表 */
    double *tw_re;      /* 旋转因子实部 */
    double *tw_im;      /* 旋转因子虚部 */
} douya_fft_t;

/* FIR 滤波器实例 */
typedef struct {
    int taps;           /* 抽头数 */
    double *coef;       /* 系数 */
    double *buf;        /* 历史样本环形缓冲 */
    int pos;            /* 当前写入位置 */
} douya_fir_t;

/* AGC 实例 */
typedef struct {
    double attack;      /* 起音系数 0~1 */
    double decay;       /* 释放系数 0~1 */
    double target;      /* 目标幅度 */
    double gain;        /* 当前增益 */
    double min_gain;
    double max_gain;
} douya_agc_t;

/* 返回 >= n 的最小 2 的幂，参数非法时返回 0 */
int douya_next_pow2(int n);

/* 创建/销毁 FFT 实例，失败返回 NULL */
douya_fft_t *douya_fft_create(int n);
void douya_fft_destroy(douya_fft_t *f);

/* 原地复数 FFT，inverse!=0 时执行逆变换（自带 1/n 归一化） */
int douya_fft_exec(douya_fft_t *f, double *re, double *im, int inverse);

/* 生成窗函数系数表，len 为长度 */
void douya_window(double *out, int len, int type);

/* 计算功率谱（dB），iq 为交错存放的 I/Q 样本，共 n 个复样本
 * out_db 长度必须为 n，已经做 fftshift，ref_db 为参考电平偏置
 * 返回 0 表示成功，其他值为错误码 */
int douya_spectrum_db(const double *i, const double *q, double *out_db,
                      int n, int window, double ref_db);

/* FIR 创建/销毁/处理 */
douya_fir_t *douya_fir_create(const double *coef, int taps);
void douya_fir_destroy(douya_fir_t *f);
double douya_fir_process(douya_fir_t *f, double x);
void douya_fir_reset(douya_fir_t *f);

/* 正交解调（FM）：输出相邻样本相位差的归一化音频 */
void douya_quadrature_demod(const double *i, const double *q, double *out, int n);

/* 包络检波（AM）：输出幅度 */
void douya_envelope(const double *i, const double *q, double *out, int n);

/* 复数取模并转 dB */
void douya_mag_db(const double *i, const double *q, double *out, int n);

/* AGC 初始化与逐样本处理 */
void douya_agc_init(douya_agc_t *a, double attack, double decay, double target);
double douya_agc_process(douya_agc_t *a, double x);

/* 版本号字符串 */
const char *douya_version(void);

#ifdef __cplusplus
}
#endif

#endif /* DOUYA_DSP_CORE_H */
