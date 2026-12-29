package com.orvessa.pay

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class SessionStoreTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()

    @Test
    fun theTokensAreKeptAsPlainTextInSharedPreferences() {
        SessionStore(context).session = Session("access-123", "refresh-456", 99)
        val raw = context.getSharedPreferences("session", Context.MODE_PRIVATE)
        assertEquals("access-123", raw.getString("access_token", null))
        assertEquals("refresh-456", raw.getString("refresh_token", null))
    }

    @Test
    fun signingOutRemovesTheTokensButKeepsTheDevice() {
        val store = SessionStore(context)
        val device = store.deviceId
        store.session = Session("a", "r", 1)
        store.session = null
        assertNull(store.session)
        assertEquals(device, SessionStore(context).deviceId)
    }
}
