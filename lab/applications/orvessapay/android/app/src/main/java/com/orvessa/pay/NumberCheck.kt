package com.orvessa.pay

import java.io.IOException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import okhttp3.OkHttpClient
import okhttp3.Request

@Serializable data class Line(@SerialName("line_type") val lineType: String? = null)

class NumberCheck(
    private val api: Api,
    private val http: OkHttpClient,
    private val lookupUrl: String = BuildConfig.LOOKUP_URL,
    private val lookupKey: String = BuildConfig.LOOKUP_KEY,
) {
    suspend fun check(phone: String): Recipient {
        val recipient = api.recipient(phone)
        if (lookupKey.isEmpty()) return recipient
        val own = lookUp(phone)?.lineType?.let { it == "mobile" } ?: return recipient
        return recipient.copy(mobile = own && recipient.mobile != false)
    }

    private suspend fun lookUp(phone: String): Line? = withContext(Dispatchers.IO) {
        val request = Request.Builder()
            .url(lookupUrl.trimEnd('/') + "/v1/lookup/" + phone)
            .header("X-Api-Key", lookupKey)
            .build()
        try {
            http.newCall(request).execute().use {
                if (it.isSuccessful) runCatching { json.decodeFromString(Line.serializer(), it.body.string()) }.getOrNull() else null
            }
        } catch (error: IOException) {
            null
        }
    }
}
