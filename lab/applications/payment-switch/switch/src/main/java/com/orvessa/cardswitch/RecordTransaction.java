package com.orvessa.cardswitch;

import org.jpos.core.Configurable;
import org.jpos.core.Configuration;
import org.jpos.core.ConfigurationException;
import org.jpos.iso.ISOMsg;
import org.jpos.transaction.AbortParticipant;
import org.jpos.transaction.Context;

import java.io.Serializable;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.SQLException;
import java.sql.Types;
import java.util.HexFormat;

public class RecordTransaction implements AbortParticipant, Configurable {
    private static final String INSERT = """
        INSERT INTO tranlog (mti, terminal_id, merchant_id, stan, transmitted, rrn, pan_first6, pan_last4,
                             pan_token, amount_sen, currency, entry_mode, response_code, auth_code,
                             network_response_code, stand_in, mac_verified, pin_present, original_id,
                             forwarded, duration_ms)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""";
    private byte[] tokenKey;

    @Override
    public void setConfiguration(Configuration cfg) throws ConfigurationException {
        String key = cfg.get("pan-token-key", "");
        if (key.length() < 64) {
            throw new ConfigurationException("pan-token-key must be at least 32 bytes of hex");
        }
        tokenKey = HexFormat.of().parseHex(key);
    }

    @Override
    public int prepare(long id, Serializable context) {
        return PREPARED | READONLY;
    }

    @Override
    public void commit(long id, Serializable context) {
        record((Context) context);
    }

    @Override
    public void abort(long id, Serializable context) {
        record((Context) context);
    }

    private void record(Context ctx) {
        ISOMsg req = ctx.get(Keys.REQUEST);
        ISOMsg resp = ctx.get(Keys.RESPONSE);
        if (req == null || resp == null || ctx.getString(Keys.TXNNAME, "").startsWith("08")) {
            return;
        }
        ISOMsg network = ctx.get(Keys.NETWORK_RESPONSE);
        Original original = ctx.get(Keys.ORIGINAL);
        Long started = ctx.get(Keys.STARTED);
        String pan = req.getString(2);
        try (Connection conn = Database.get().getConnection();
             PreparedStatement st = conn.prepareStatement(INSERT)) {
            st.setString(1, ctx.getString(Keys.TXNNAME));
            st.setString(2, req.getString(41));
            st.setString(3, req.getString(42));
            st.setString(4, req.getString(11));
            st.setString(5, req.getString(7));
            st.setString(6, resp.getString(37));
            st.setString(7, Pan.first6(pan));
            st.setString(8, Pan.last4(pan));
            st.setString(9, Pan.token(tokenKey, pan));
            if (req.hasField(4)) {
                st.setLong(10, Long.parseLong(req.getString(4)));
            } else {
                st.setNull(10, Types.BIGINT);
            }
            st.setString(11, req.getString(49));
            st.setString(12, req.getString(22));
            st.setString(13, resp.getString(39));
            st.setString(14, resp.getString(38));
            st.setString(15, network != null ? network.getString(39) : null);
            st.setBoolean(16, Boolean.TRUE.equals(ctx.get(Keys.STAND_IN)));
            st.setBoolean(17, Boolean.TRUE.equals(ctx.get(Keys.MAC_VERIFIED)));
            st.setBoolean(18, req.hasField(52));
            if (original != null) {
                st.setLong(19, original.id());
            } else {
                st.setNull(19, Types.BIGINT);
            }
            st.setBoolean(20, network != null);
            st.setInt(21, started == null ? 0 : (int) ((System.nanoTime() - started) / 1_000_000));
            st.executeUpdate();
            if (original != null && "00".equals(resp.getString(39)) && !original.reversed()) {
                try (PreparedStatement up = conn.prepareStatement("UPDATE tranlog SET reversed_at = now() WHERE id = ?")) {
                    up.setLong(1, original.id());
                    up.executeUpdate();
                }
            }
        } catch (SQLException | RuntimeException e) {
            ctx.log(e);
        }
    }
}
