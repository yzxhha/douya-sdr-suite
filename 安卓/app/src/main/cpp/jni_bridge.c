// 豆芽 SDR 套件（安卓版）——JNI 桥接的 C 侧实现
// 说明：本文件只做参数编排与内存管理，真正的运算全部调用共享的 dsp_core.c，
// 与 Windows 桌面版通过 ctypes 调用的完全是同一份代码。
#include <jni.h>
#include <stdlib.h>
#include <string.h>

#include "dsp_core.h"

/* 把 Java 浮点数组转成 C 堆内存，调用方负责 free。 */
static float *copy_float_array(JNIEnv *env, jfloatArray array, jsize *length) {
    if (array == NULL) {
        *length = 0;
        return NULL;
    }
    jsize len = (*env)->GetArrayLength(env, array);
    jfloat *elements = (*env)->GetFloatArrayElements(env, array, NULL);
    if (elements == NULL) {
        *length = 0;
        return NULL;
    }
    float *buffer = (float *) malloc(sizeof(float) * (size_t) len);
    if (buffer != NULL) {
        memcpy(buffer, elements, sizeof(float) * (size_t) len);
    }
    (*env)->ReleaseFloatArrayElements(env, array, elements, JNI_ABORT);
    *length = len;
    return buffer;
}

/* 把 C 浮点缓冲区回传给 Java 数组。 */
static jfloatArray new_float_array(JNIEnv *env, const float *data, jsize length) {
    jfloatArray result = (*env)->NewFloatArray(env, length);
    if (result == NULL) {
        return NULL;
    }
    if (length > 0 && data != NULL) {
        (*env)->SetFloatArrayRegion(env, result, 0, length, data);
    }
    return result;
}

/* 把交错 I/Q 拆成独立的 I、Q 双精度数组。 */
static int split_iq(const float *input, jsize count, double **i_out, double **q_out) {
    double *i_buf = (double *) calloc((size_t) count, sizeof(double));
    double *q_buf = (double *) calloc((size_t) count, sizeof(double));
    if (i_buf == NULL || q_buf == NULL) {
        free(i_buf);
        free(q_buf);
        return 0;
    }
    for (jsize k = 0; k < count; ++k) {
        i_buf[k] = (double) input[k * 2];
        q_buf[k] = (double) input[k * 2 + 1];
    }
    *i_out = i_buf;
    *q_out = q_buf;
    return 1;
}

/* 版本号：返回形如 "1.0.0" 的字符串。 */
JNIEXPORT jstring JNICALL
Java_com_douya_sdr_dsp_DspNative_nativeVersion(JNIEnv *env, jobject thiz) {
    (void) thiz;
    return (*env)->NewStringUTF(env, douya_version());
}

/* 功率谱（dB），长度等于 fftSize，已做 fftshift。 */
JNIEXPORT jfloatArray JNICALL
Java_com_douya_sdr_dsp_DspNative_nativeSpectrumDb(JNIEnv *env, jobject thiz,
                                                  jfloatArray iq, jint fftSize, jint windowType) {
    (void) thiz;
    jsize len = 0;
    float *input = copy_float_array(env, iq, &len);
    if (input == NULL || fftSize <= 0 || len < fftSize * 2) {
        free(input);
        return new_float_array(env, NULL, 0);
    }

    double *i_buf = NULL;
    double *q_buf = NULL;
    if (!split_iq(input, fftSize, &i_buf, &q_buf)) {
        free(input);
        return new_float_array(env, NULL, 0);
    }
    free(input);

    double *out = (double *) calloc((size_t) fftSize, sizeof(double));
    if (out == NULL) {
        free(i_buf);
        free(q_buf);
        return new_float_array(env, NULL, 0);
    }

    int rc = douya_spectrum_db(i_buf, q_buf, out, (int) fftSize, (int) windowType, 0.0);
    free(i_buf);
    free(q_buf);
    if (rc != 0) {
        free(out);
        return new_float_array(env, NULL, 0);
    }

    float *out_f = (float *) calloc((size_t) fftSize, sizeof(float));
    if (out_f == NULL) {
        free(out);
        return new_float_array(env, NULL, 0);
    }
    for (jint k = 0; k < fftSize; ++k) {
        out_f[k] = (float) out[k];
    }
    free(out);

    jfloatArray result = new_float_array(env, out_f, fftSize);
    free(out_f);
    return result;
}

/* 正交解调，输出长度等于复样本数。 */
JNIEXPORT jfloatArray JNICALL
Java_com_douya_sdr_dsp_DspNative_nativeQuadratureDemod(JNIEnv *env, jobject thiz,
                                                       jfloatArray iq) {
    (void) thiz;
    jsize len = 0;
    float *input = copy_float_array(env, iq, &len);
    jsize count = len / 2;
    if (input == NULL || count <= 0) {
        free(input);
        return new_float_array(env, NULL, 0);
    }
    double *i_buf = NULL;
    double *q_buf = NULL;
    if (!split_iq(input, count, &i_buf, &q_buf)) {
        free(input);
        return new_float_array(env, NULL, 0);
    }
    free(input);

    double *out = (double *) calloc((size_t) count, sizeof(double));
    float *out_f = (float *) calloc((size_t) count, sizeof(float));
    if (out != NULL && out_f != NULL) {
        douya_quadrature_demod(i_buf, q_buf, out, (int) count);
        for (jsize k = 0; k < count; ++k) {
            out_f[k] = (float) out[k];
        }
    }
    free(i_buf);
    free(q_buf);
    free(out);

    jfloatArray result = new_float_array(env, out_f, count);
    free(out_f);
    return result;
}

/* 包络检波（AM），输出长度等于复样本数。 */
JNIEXPORT jfloatArray JNICALL
Java_com_douya_sdr_dsp_DspNative_nativeEnvelope(JNIEnv *env, jobject thiz,
                                                jfloatArray iq) {
    (void) thiz;
    jsize len = 0;
    float *input = copy_float_array(env, iq, &len);
    jsize count = len / 2;
    if (input == NULL || count <= 0) {
        free(input);
        return new_float_array(env, NULL, 0);
    }
    double *i_buf = NULL;
    double *q_buf = NULL;
    if (!split_iq(input, count, &i_buf, &q_buf)) {
        free(input);
        return new_float_array(env, NULL, 0);
    }
    free(input);

    double *out = (double *) calloc((size_t) count, sizeof(double));
    float *out_f = (float *) calloc((size_t) count, sizeof(float));
    if (out != NULL && out_f != NULL) {
        douya_envelope(i_buf, q_buf, out, (int) count);
        for (jsize k = 0; k < count; ++k) {
            out_f[k] = (float) out[k];
        }
    }
    free(i_buf);
    free(q_buf);
    free(out);

    jfloatArray result = new_float_array(env, out_f, count);
    free(out_f);
    return result;
}

/* 自动增益控制：逐样本处理 I、Q 两路，输出长度与原输入一致。 */
JNIEXPORT jfloatArray JNICALL
Java_com_douya_sdr_dsp_DspNative_nativeAgc(JNIEnv *env, jobject thiz,
                                           jfloatArray iq, jfloat target) {
    (void) thiz;
    jsize len = 0;
    float *input = copy_float_array(env, iq, &len);
    jsize count = len / 2;
    if (input == NULL || count <= 0) {
        free(input);
        return new_float_array(env, NULL, 0);
    }

    float *out_f = (float *) calloc((size_t) len, sizeof(float));
    if (out_f == NULL) {
        free(input);
        return new_float_array(env, NULL, 0);
    }

    douya_agc_t agc_i;
    douya_agc_t agc_q;
    /* 起音 0.05、释放 0.01，目标幅度由上层传入 */
    douya_agc_init(&agc_i, 0.05, 0.01, (double) target);
    douya_agc_init(&agc_q, 0.05, 0.01, (double) target);
    for (jsize k = 0; k < count; ++k) {
        double vi = (double) input[k * 2];
        double vq = (double) input[k * 2 + 1];
        out_f[k * 2] = (float) douya_agc_process(&agc_i, vi);
        out_f[k * 2 + 1] = (float) douya_agc_process(&agc_q, vq);
    }
    free(input);

    jfloatArray result = new_float_array(env, out_f, len);
    free(out_f);
    return result;
}
