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
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class NumberCheckTest {
    private val backend = MockWebServer()
    private val operator = MockWebServer()
    private val context = ApplicationProvider.getApplicationContext<Context>()
    private lateinit var api: Api

    private fun json(code: Int, body: String) = MockResponse.Builder().code(code).body(body).build()

    @Before
    fun start() {
        backend.start()
        operator.start()
        val store = SessionStore(context)
        store.session = Session("A1", "R1", Long.MAX_VALUE)
        api = Api(backend.url("/").toString(), store, OkHttpClient())
    }

    @After
    fun stop() {
        backend.close()
        operator.close()
    }

    @Test
    fun withAKeyTheAppAsksTheOperatorItselfAndEitherAnswerOfNoMobileLineWins() = runTest {
        backend.enqueue(json(200, """{"phone":"+60011110002","name":"Wei Ming T.","mobile":true}"""))
        operator.enqueue(json(200, """{"number":"+60011110002","line_type":"fixed"}"""))
        val check = NumberCheck(api, OkHttpClient(), operator.url("/").toString(), "key-1")
        assertEquals(false, check.check("+60011110002").mobile)
        val asked = operator.takeRequest()
        assertEquals("key-1", asked.headers["X-Api-Key"])
        assertEquals("/v1/lookup/+60011110002", asked.url.encodedPath)
        backend.enqueue(json(200, """{"phone":"+60011110002","name":"Wei Ming T.","mobile":false}"""))
        operator.enqueue(json(200, """{"number":"+60011110002","line_type":"mobile"}"""))
        assertEquals(false, check.check("+60011110002").mobile)
    }

    @Test
    fun withAKeyAnOperatorThatCannotAnswerLeavesTheBackendsAnswer() = runTest {
        backend.enqueue(json(200, """{"phone":"+60011110002","name":"Wei Ming T.","mobile":null}"""))
        operator.enqueue(json(401, """{"detail":"invalid api key"}"""))
        val check = NumberCheck(api, OkHttpClient(), operator.url("/").toString(), "key-1")
        assertNull(check.check("+60011110002").mobile)
    }

    @Test
    fun withoutAKeyTheBackendsAnswerIsUsedAndTheOperatorIsNotAsked() = runTest {
        backend.enqueue(json(200, """{"phone":"+60011110002","name":"Wei Ming T.","mobile":true}"""))
        val found = NumberCheck(api, OkHttpClient(), operator.url("/").toString(), "").check("+60011110002")
        assertEquals("Wei Ming T.", found.name)
        assertEquals(true, found.mobile)
        assertEquals(0, operator.requestCount)
    }
}
