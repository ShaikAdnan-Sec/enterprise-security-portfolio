package com.orvessa.pay

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import kotlinx.coroutines.test.runTest
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.OkHttpClient
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class ApiTest {
    private val server = MockWebServer()
    private val context = ApplicationProvider.getApplicationContext<Context>()
    private lateinit var store: SessionStore
    private lateinit var api: Api

    private fun json(code: Int, body: String) = MockResponse.Builder().code(code).body(body).addHeader("Content-Type", "application/json").build()

    private val tokens = """{"access_token":"A1","refresh_token":"R1","expires_in":300,"token_type":"Bearer"}"""

    @Before
    fun start() {
        server.start()
        store = SessionStore(context)
        store.session = null
        api = Api(server.url("/").toString(), store, OkHttpClient(), clock = { 1_000_000 })
    }

    @After
    fun stop() = server.close()

    @Test
    fun signingInTakesThePasswordThenTheCodeAndKeepsTheTokens() = runTest {
        server.enqueue(json(200, """{"challenge_id":"ch-1","channel":"sms","destination":"+6001****0002","expires_in":300}"""))
        server.enqueue(json(200, tokens))
        val challenge = api.login("+60011110002", "secret")
        api.verify(challenge.challengeId, "123456")
        assertEquals("/v1/auth/login", server.takeRequest().url.encodedPath)
        val verify = server.takeRequest()
        assertTrue(verify.body!!.utf8().contains("\"challenge_id\":\"ch-1\""))
        assertEquals("android", verify.headers["X-Device-Platform"])
        assertEquals(Session("A1", "R1", 1_000_000 + 300_000), store.session)
    }

    @Test
    fun aRefusedTokenIsRefreshedOnceAndTheRequestRepeated() = runTest {
        store.session = Session("old", "R0", 9_000_000)
        server.enqueue(json(401, """{"detail":"invalid token"}"""))
        server.enqueue(json(200, tokens))
        server.enqueue(json(200, """{"wallet_id":"W1","balance":"12.50","currency":"MYR"}"""))
        assertEquals("12.50", api.wallet().balance)
        assertEquals("Bearer old", server.takeRequest().headers["Authorization"])
        assertTrue(server.takeRequest().body!!.utf8().contains("R0"))
        assertEquals("Bearer A1", server.takeRequest().headers["Authorization"])
    }

    @Test
    fun anExpiredSessionThatCannotBeRefreshedSignsTheCustomerOut() = runTest {
        store.session = Session("old", "R0", 0)
        server.enqueue(json(401, """{"detail":"session expired"}"""))
        val failure = runCatching { api.wallet() }.exceptionOrNull() as ApiError
        assertEquals(401, failure.status)
        assertFalse(api.signedIn)
    }

    @Test
    fun aTransferSendsTheRecipientTheAmountAndTheKeyItIsGiven() = runTest {
        store.session = Session("A1", "R1", 9_000_000)
        val tx = """{"tx_id":"T1","type":"P2P_TRANSFER","status":"SUCCESS","amount":"5.00","currency":"MYR","debit_wallet":"W1","credit_wallet":"W2","created_at":"2026-12-29T10:00:00Z"}"""
        server.enqueue(json(201, tx))
        api.transfer("+60011110002", "5.00", "lunch", "key-1")
        val sent = server.takeRequest().body!!.utf8()
        assertTrue(sent.contains("\"to_phone\":\"+60011110002\"") && sent.contains("\"amount\":\"5.00\"") && sent.contains("\"idempotency_key\":\"key-1\""))
    }

    @Test
    fun aTokenAboutToExpireIsRefreshedBeforeTheRequest() = runTest {
        store.session = Session("old", "R0", 1_000_000 + 10_000)
        server.enqueue(json(200, tokens))
        server.enqueue(json(200, """{"wallet_id":"W1","balance":"3.00","currency":"MYR"}"""))
        assertEquals("3.00", api.wallet().balance)
        assertEquals("/v1/auth/token/refresh", server.takeRequest().url.encodedPath)
        assertEquals("Bearer A1", server.takeRequest().headers["Authorization"])
    }

    @Test
    fun aRefreshThatFailsForAnotherReasonKeepsTheSessionAndSaysWhy() = runTest {
        store.session = Session("old", "R0", 0)
        server.enqueue(json(503, """{"detail":"identity unavailable"}"""))
        val failure = runCatching { api.wallet() }.exceptionOrNull() as ApiError
        assertEquals("identity unavailable", failure.message)
        assertTrue(api.signedIn)
    }

    @Test
    fun anAnswerTheAppCannotReadIsAnErrorNotACrash() = runTest {
        store.session = Session("A1", "R1", 9_000_000)
        server.enqueue(json(200, """{"unexpected":true}"""))
        val failure = runCatching { api.wallet() }.exceptionOrNull()
        assertTrue(failure is ApiError)
    }

    @Test
    fun theServersReasonIsShownWhenARequestFails() = runTest {
        store.session = Session("A1", "R1", 9_000_000)
        server.enqueue(json(404, """{"detail":"no OrvessaPay account for that number"}"""))
        val failure = runCatching { api.recipient("+60099999999") }.exceptionOrNull() as ApiError
        assertEquals("no OrvessaPay account for that number", failure.message)
    }
}
