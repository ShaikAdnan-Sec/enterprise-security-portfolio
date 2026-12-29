package com.orvessa.pay

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import java.time.Instant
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
class NumberCheckTest {
    private val backend = MockWebServer()
    private val operator = MockWebServer()
    private val context = ApplicationProvider.getApplicationContext<Context>()
    private lateinit var api: Api

    private fun json(body: String) = MockResponse.Builder().code(200).body(body).build()

    @Before
    fun start() {
        backend.start()
        operator.start()
        val store = SessionStore(context)
        store.session = Session("A1", "R1", Long.MAX_VALUE)
        api = Api(backend.url("/").toString(), store, OkHttpClient())
        backend.enqueue(json("""{"phone":"+60011110002","name":"Benjamin T.","sim_changed_recently":false}"""))
    }

    @After
    fun stop() {
        backend.close()
        operator.close()
    }

    @Test
    fun withAKeyTheAppAsksTheOperatorItself() = runTest {
        operator.enqueue(json("""{"number":"+60011110002","sim_changed_at":"2026-12-28T09:00:00.000000+00:00"}"""))
        val check = NumberCheck(api, OkHttpClient(), operator.url("/").toString(), "key-1", now = { Instant.parse("2026-12-29T09:00:00Z") })
        val found = check.check("+60011110002")
        assertTrue(found.simChangedRecently)
        val asked = operator.takeRequest()
        assertEquals("key-1", asked.headers["X-Api-Key"])
        assertEquals("/v1/lookup/+60011110002", asked.url.encodedPath)
    }

    @Test
    fun withoutAKeyTheBackendsAnswerIsUsedAndTheOperatorIsNotAsked() = runTest {
        val check = NumberCheck(api, OkHttpClient(), operator.url("/").toString(), "")
        val found = check.check("+60011110002")
        assertEquals("Benjamin T.", found.name)
        assertFalse(found.simChangedRecently)
        assertEquals(0, operator.requestCount)
    }
}
