package com.orvessa.pay

import androidx.compose.ui.test.ComposeTimeoutException
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.test.ext.junit.runners.AndroidJUnit4
import java.math.BigDecimal
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class CustomerJourneyTest {
    @get:Rule
    val rule = createAndroidComposeRule<MainActivity>()

    private fun waitFor(matcher: SemanticsMatcher) {
        try {
            rule.waitUntil(30_000) { rule.onAllNodes(matcher).fetchSemanticsNodes().isNotEmpty() }
        } catch (timeout: ComposeTimeoutException) {
            val shown = rule.onAllNodes(hasTestTag("error")).fetchSemanticsNodes()
                .joinToString { node -> node.config[SemanticsProperties.Text].joinToString("") { it.text } }
            throw AssertionError("waited 30 s for ${matcher.description}; the app shows: $shown", timeout)
        }
    }

    private fun text(tag: String) =
        rule.onNodeWithTag(tag).fetchSemanticsNode().config[SemanticsProperties.Text].joinToString("") { it.text }

    private fun amount(tag: String) = BigDecimal(text(tag).substringAfter(' '))

    @Test
    fun aCustomerSignsInWithTheCodeSendsMoneyAndAsksOraForTheBalance() {
        val phone = Device.arg("phone")
        val seen = Device.messages(phone).size
        rule.onNodeWithTag("phone").performTextInput(phone)
        rule.onNodeWithTag("password").performTextInput(Device.arg("password"))
        rule.onNodeWithTag("sign-in").performClick()
        waitFor(hasTestTag("code"))
        rule.onNodeWithTag("code").performTextInput(Device.code(phone, seen))
        rule.onNodeWithTag("verify").performClick()
        waitFor(hasTestTag("balance"))
        val before = amount("balance")

        rule.onNodeWithTag("open-send").performClick()
        rule.onNodeWithTag("recipient-phone").performTextInput(Device.arg("recipient"))
        rule.onNodeWithTag("find").performScrollTo().performClick()
        waitFor(hasTestTag("recipient"))
        assertTrue(text("recipient").startsWith("To "))
        rule.onNodeWithTag("amount").performScrollTo().performTextInput("1.00")
        rule.onNodeWithTag("note").performScrollTo().performTextInput("from the app")
        rule.onNodeWithTag("send").performScrollTo().performClick()
        waitFor(hasTestTag("sent"))
        assertTrue(text("sent").endsWith("success"))
        rule.onNodeWithTag("done").performScrollTo().performClick()
        waitFor(hasTestTag("balance"))
        rule.waitUntil(30_000) { amount("balance") == before - BigDecimal("1.00") }

        rule.onNodeWithTag("open-support").performClick()
        rule.onNodeWithTag("message").performTextInput("What is my balance?")
        rule.onNodeWithTag("ask").performClick()
        waitFor(hasText("Ora: ", substring = true))
        val reply = rule.onAllNodes(hasText("Ora: ", substring = true)).fetchSemanticsNodes().last().config[SemanticsProperties.Text].joinToString("") { it.text }
        assertTrue(reply, reply.contains((before - BigDecimal("1.00")).toPlainString()))
        assertEquals(true, rule.activity.window.attributes.flags and android.view.WindowManager.LayoutParams.FLAG_SECURE != 0)
    }
}
