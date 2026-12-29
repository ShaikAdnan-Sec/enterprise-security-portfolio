package com.orvessa.pay

import java.io.IOException
import java.time.Duration
import java.time.Instant
import java.time.OffsetDateTime
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import okhttp3.OkHttpClient
import okhttp3.Request

@Serializable data class Line(@SerialName("sim_changed_at") val simChangedAt: String? = null)

class NumberCheck(
    private val api: Api,
    private val http: OkHttpClient,
    private val lookupUrl: String = BuildConfig.LOOKUP_URL,
    private val lookupKey: String = BuildConfig.LOOKUP_KEY,
    private val now: () -> Instant = Instant::now,
) {
    suspend fun check(phone: String): Recipient {
        val recipient = api.recipient(phone)
        if (lookupKey.isEmpty()) return recipient
        val line = lookUp(phone) ?: return recipient
        val moved = line.simChangedAt?.let { OffsetDateTime.parse(it).toInstant() }
        return recipient.copy(simChangedRecently = moved != null && Duration.between(moved, now()) < Duration.ofDays(7))
    }

    private suspend fun lookUp(phone: String): Line? = withContext(Dispatchers.IO) {
        val request = Request.Builder()
            .url(lookupUrl.trimEnd('/') + "/v1/lookup/" + phone)
            .header("X-Api-Key", lookupKey)
            .build()
        try {
            http.newCall(request).execute().use {
                if (it.isSuccessful) json.decodeFromString(Line.serializer(), it.body.string()) else null
            }
        } catch (error: IOException) {
            null
        }
    }
}
