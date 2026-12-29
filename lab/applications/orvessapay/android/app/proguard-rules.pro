-keepattributes *Annotation*, InnerClasses
-keepclassmembers @kotlinx.serialization.Serializable class com.orvessa.pay.** {
    *** Companion;
    kotlinx.serialization.KSerializer serializer(...);
}
