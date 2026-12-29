package com.orvessa.pay

import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test
import org.w3c.dom.Element

class NetworkConfigTest {
    private fun config(sourceSet: String) =
        DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(File("src/$sourceSet/res/xml/network_security_config.xml")).documentElement

    private fun Element.all(tag: String) = getElementsByTagName(tag).let { list -> (0 until list.length).map { list.item(it) as Element } }

    @Test
    fun theReleaseConfigurationRefusesCleartextAndTrustsTheSystemAuthoritiesWithoutPins() {
        val release = config("main")
        assertEquals("false", release.all("base-config").single().getAttribute("cleartextTrafficPermitted"))
        assertEquals(listOf("system"), release.all("certificates").map { it.getAttribute("src") })
        assertEquals(0, release.all("pin-set").size)
        assertEquals(0, release.all("domain-config").size)
        assertEquals(0, release.all("debug-overrides").size)
    }

    @Test
    fun theTestAuthorityIsTrustedOnlyInDebugBuildsAndOverridesNoPin() {
        val debug = config("debug")
        val override = debug.all("debug-overrides").single()
        assertEquals(listOf("@raw/test_authority"), override.all("certificates").map { it.getAttribute("src") })
        assertFalse(override.all("certificates").any { it.getAttribute("overridePins") == "true" })
        assertEquals(0, debug.all("pin-set").size)
    }
}
