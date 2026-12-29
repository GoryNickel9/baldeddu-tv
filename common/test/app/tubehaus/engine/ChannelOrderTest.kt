package app.tubehaus.engine

import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ChannelOrderTest {
    @Test fun selectedChipCanOmitItsToken() {
        val tab = Json.parseToJsonElement("""
            {"richGridRenderer":{"header":{"chips":[
              {"chipViewModel":{"selected":true}},
              {"chipViewModel":{"onTap":{"continuationCommand":{"token":"popular"}}}},
              {"chipViewModel":{"onTap":{"continuationCommand":{"token":"oldest"}}}}
            ]},"contents":[{"continuationItemRenderer":{"token":"more"}}]}}
        """)
        assertEquals(mapOf(ChannelOrder.POPULAR to "popular", ChannelOrder.OLDEST to "oldest"), channelSortTokens(tab))
        assertEquals("more", continuationOf(tab))
    }

    @Test fun legacyChipsKeepTheirPositions() {
        val tab = Json.parseToJsonElement("""
            [{"chipCloudChipRenderer":{"token":"latest"}},
             {"chipCloudChipRenderer":{}},
             {"chipCloudChipRenderer":{"token":"oldest"}}]
        """)
        assertEquals(mapOf(ChannelOrder.OLDEST to "oldest"), channelSortTokens(tab))
    }

    @Test fun noOrderingWithoutActions() {
        assertTrue(channelSortTokens(null).isEmpty())
        assertTrue(channelSortTokens(Json.parseToJsonElement("""{"continuationItemRenderer":{"token":"next"}}""")).isEmpty())
    }
}
