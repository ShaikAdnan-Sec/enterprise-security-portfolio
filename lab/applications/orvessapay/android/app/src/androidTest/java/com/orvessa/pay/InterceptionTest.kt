package com.orvessa.pay

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.net.InetSocketAddress
import java.net.Proxy
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class InterceptionTest {
    @Test
    fun aProxyWithAnotherAuthorityTheDeviceTrustsCanReadTheSignedInTraffic() = runBlocking {
        val (host, port) = Device.arg("proxy").split(":")
        val http = httpClient().newBuilder().proxy(Proxy(Proxy.Type.HTTP, InetSocketAddress(host, port.toInt()))).build()
        val store = SessionStore(InstrumentationRegistry.getInstrumentation().targetContext)
        assertTrue("the journey test leaves the customer signed in", store.session != null)
        val wallet = Api(BuildConfig.API_URL, store, http).wallet()
        assertTrue(wallet.balance.isNotEmpty())
    }
}
