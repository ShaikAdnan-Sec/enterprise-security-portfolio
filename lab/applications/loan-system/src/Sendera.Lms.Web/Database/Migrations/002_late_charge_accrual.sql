ALTER TABLE lms.instalments ADD
    late_charge_accrued decimal(12, 2) NOT NULL CONSTRAINT df_instalments_la DEFAULT 0,
    late_accrued_to date NULL;
GO

CREATE UNIQUE INDEX ux_repayments_channel_reference ON lms.repayments (channel, reference) WHERE reference IS NOT NULL;
