package com.orvessa.pay

import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element

class AppLogicTest {
    @Test
    fun amountsAreTakenWithAtMostTwoDecimalsAndAPointOrAComma() {
        assertEquals("10.50", parseAmount(" 10.5 "))
        assertEquals("3.25", parseAmount("3,25"))
        assertEquals("7.00", parseAmount("7"))
        listOf("", "0", "0.00", "-1", "1e2", "1.234", "12.", ".5", "1 000", "abc").forEach { assertNull(it, parseAmount(it)) }
    }

    @Test
    fun aRetriedTransferKeepsItsKeyUntilItSucceedsOrChanges() {
        var made = 0
        val draft = TransferDraft { "key-${++made}" }
        val first = draft.keyFor("+60011110002", "5.00", "lunch")
        assertEquals(first, draft.keyFor("+60011110002", "5.00", "lunch"))
        assertNotEquals(first, draft.keyFor("+60011110002", "6.00", "lunch"))
        val changed = draft.keyFor("+60011110002", "6.00", "lunch")
        draft.done()
        assertNotEquals(changed, draft.keyFor("+60011110002", "6.00", "lunch"))
    }

    @Test
    fun theAppsOwnCodeWritesNothingToTheLog() {
        val sources = File("src/main/java").walkTopDown().filter { it.isFile }.map { it.readText() }.toList()
        assertTrue(sources.isNotEmpty())
        sources.forEach { source ->
            listOf("android.util.Log", "Log.", "println(", "printStackTrace", "System.out", "System.err").forEach { assertTrue(it, it !in source) }
        }
    }

    @Test
    fun backupAndDeviceTransferLeaveOutEveryKindOfAppData() {
        val rules = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(File("src/main/res/xml/data_extraction_rules.xml")).documentElement
        val everything = setOf("root", "file", "database", "sharedpref", "external")
        listOf("cloud-backup", "device-transfer").forEach { section ->
            val node = rules.getElementsByTagName(section).item(0) as Element
            val excludes = node.getElementsByTagName("exclude")
            assertEquals(everything, (0 until excludes.length).map { (excludes.item(it) as Element).getAttribute("domain") }.toSet())
            assertEquals(0, node.getElementsByTagName("include").length)
        }
    }
}
