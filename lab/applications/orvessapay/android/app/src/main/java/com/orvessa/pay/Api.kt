package com.orvessa.pay

import java.io.IOException
import java.net.InetAddress
import java.net.URLEncoder
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.DeserializationStrategy
import kotlinx.serialization.SerializationException
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import okhttp3.Dns
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody

class ApiError(val status: Int, override val message: String) : Exception(message)

@Serializable data class LoginRequest(val username: String, val password: String)
@Serializable data class Challenge(@SerialName("challenge_id") val challengeId: String, val destination: String = "")
@Serializable data class VerifyRequest(@SerialName("challenge_id") val challengeId: String, val code: String)
@Serializable data class TokenResponse(
    @SerialName("access_token") val accessToken: String,
    @SerialName("refresh_token") val refreshToken: String,
    @SerialName("expires_in") val expiresIn: Long,
)
@Serializable data class RefreshRequest(@SerialName("refresh_token") val refreshToken: String)
@Serializable data class Profile(
    @SerialName("full_name") val fullName: String,
    val phone: String,
    @SerialName("wallet_id") val walletId: String,
    val currency: String,
)
@Serializable data class Wallet(@SerialName("wallet_id") val walletId: String, val balance: String, val currency: String)
@Serializable data class Transaction(
    @SerialName("tx_id") val txId: String,
    val type: String,
    val status: String,
    val amount: String,
    val currency: String,
    @SerialName("debit_wallet") val debitWallet: String,
    @SerialName("credit_wallet") val creditWallet: String,
    val reference: String = "",
    @SerialName("created_at") val createdAt: String,
)
@Serializable data class Transactions(val transactions: List<Transaction>)
@Serializable data class Recipient(val phone: String, val name: String, val mobile: Boolean? = null)
@Serializable data class TransferRequest(
    @SerialName("to_phone") val toPhone: String,
    val amount: String,
    val note: String,
    @SerialName("idempotency_key") val idempotencyKey: String,
)
@Serializable data class AssistantRequest(val message: String, @SerialName("conversation_id") val conversationId: String? = null)
@Serializable data class AssistantReply(@SerialName("conversation_id") val conversationId: String, val reply: String)
@Serializable data class ErrorBody(val detail: String? = null)

val json = Json {
    ignoreUnknownKeys = true
    explicitNulls = false
}

fun <T> decode(serializer: DeserializationStrategy<T>, text: String): T =
    try {
        json.decodeFromString(serializer, text)
    } catch (error: SerializationException) {
        throw ApiError(0, "OrvessaPay sent an answer the app cannot read")
    } catch (error: IllegalArgumentException) {
        throw ApiError(0, "OrvessaPay sent an answer the app cannot read")
    }

fun httpClient(hostAddress: String = BuildConfig.HOST_ADDRESS): OkHttpClient {
    val builder = OkHttpClient.Builder().callTimeout(60, TimeUnit.SECONDS)
    if (hostAddress.isNotEmpty()) {
        val address = InetAddress.getByName(hostAddress)
        builder.dns { host -> if (host.endsWith(".example")) listOf(address) else Dns.SYSTEM.lookup(host) }
    }
    return builder.build()
}

class Api(
    private val baseUrl: String,
    private val store: SessionStore,
    private val http: OkHttpClient,
    private val clock: () -> Long = System::currentTimeMillis,
) {
    private val media = "application/json".toMediaType()

    suspend fun login(username: String, password: String): Challenge =
        send("POST", "/v1/auth/login", json.encodeToString(LoginRequest.serializer(), LoginRequest(username, password)), signedIn = false)
            .let { decode(Challenge.serializer(), it) }

    suspend fun verify(challengeId: String, code: String) {
        val body = send("POST", "/v1/auth/login/verify", json.encodeToString(VerifyRequest.serializer(), VerifyRequest(challengeId, code)), signedIn = false)
        keep(decode(TokenResponse.serializer(), body))
    }

    suspend fun profile(): Profile = decode(Profile.serializer(), send("GET", "/v1/me"))

    suspend fun wallet(): Wallet = decode(Wallet.serializer(), send("GET", "/v1/wallet"))

    suspend fun transactions(): List<Transaction> =
        decode(Transactions.serializer(), send("GET", "/v1/transactions?limit=20")).transactions

    suspend fun recipient(phone: String): Recipient =
        decode(Recipient.serializer(), send("GET", "/v1/recipients?phone=" + URLEncoder.encode(phone, "UTF-8")))

    suspend fun transfer(phone: String, amount: String, note: String, idempotencyKey: String): Transaction {
        val request = TransferRequest(phone, amount, note, idempotencyKey)
        return decode(Transaction.serializer(), send("POST", "/v1/transfers", json.encodeToString(TransferRequest.serializer(), request)))
    }

    suspend fun ask(message: String, conversationId: String?): AssistantReply {
        val request = AssistantRequest(message, conversationId)
        return decode(
            AssistantReply.serializer(),
            send("POST", "/v1/support/assistant/messages", json.encodeToString(AssistantRequest.serializer(), request)),
        )
    }

    suspend fun signOut() {
        val session = store.session ?: return
        store.session = null
        runCatching {
            send("POST", "/v1/auth/logout", json.encodeToString(RefreshRequest.serializer(), RefreshRequest(session.refreshToken)), signedIn = false)
        }
    }

    val signedIn: Boolean get() = store.session != null

    private fun keep(tokens: TokenResponse) {
        store.session = Session(tokens.accessToken, tokens.refreshToken, clock() + tokens.expiresIn * 1000)
    }

    private suspend fun refresh(): Boolean {
        val session = store.session ?: return false
        return try {
            val body = send("POST", "/v1/auth/token/refresh", json.encodeToString(RefreshRequest.serializer(), RefreshRequest(session.refreshToken)), signedIn = false)
            keep(decode(TokenResponse.serializer(), body))
            true
        } catch (error: ApiError) {
            if (error.status != 401) throw error
            store.session = null
            false
        }
    }

    private suspend fun send(method: String, path: String, body: String? = null, signedIn: Boolean = true): String {
        if (signedIn) {
            val session = store.session ?: throw ApiError(401, "Please sign in again")
            if (session.expiresAt < clock() + 30_000 && !refresh()) throw ApiError(401, "Please sign in again")
        }
        val first = exchange(method, path, body, signedIn)
        if (first.first == 401 && signedIn && refresh()) {
            return check(exchange(method, path, body, true))
        }
        return check(first)
    }

    private fun check(result: Pair<Int, String>): String {
        val (status, text) = result
        if (status in 200..299) return text
        val detail = runCatching { json.decodeFromString(ErrorBody.serializer(), text).detail }.getOrNull()
        throw ApiError(status, detail ?: "The request could not be completed ($status)")
    }

    private suspend fun exchange(method: String, path: String, body: String?, signedIn: Boolean): Pair<Int, String> =
        withContext(Dispatchers.IO) {
            val request = Request.Builder()
                .url(baseUrl.trimEnd('/') + path)
                .header("X-Device-Id", store.deviceId)
                .header("X-Device-Platform", "android")
                .header("X-App-Version", BuildConfig.VERSION_NAME)
                .method(method, body?.toRequestBody(media))
            if (signedIn) store.session?.let { request.header("Authorization", "Bearer ${it.accessToken}") }
            try {
                http.newCall(request.build()).execute().use { it.code to it.body.string() }
            } catch (error: IOException) {
                throw ApiError(0, "OrvessaPay cannot be reached")
            }
        }
}
