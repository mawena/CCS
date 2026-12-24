# kotlinx.serialization et OkHttp fournissent leurs propres règles.
-dontwarn org.bouncycastle.**
-dontwarn org.conscrypt.**
-dontwarn org.openjsse.**
# ONNX Runtime : classes créées et lues par sa bibliothèque native.
-keep class ai.onnxruntime.** { *; }
