# Include only in the dedicated dev agent server. Route the regular report
# flow to the dev ledger; other report families and pages stay on sim.
location ~ "^/(?:\(S\([^)]+\)\)/)?Report/(?:GetReportLimitDays|GetCompanyGames|GetPeriodData|GetReportSummary|GetLedgerSummary|GetReportMemberSummary|GetReportBetDetail)/?$" {
    rewrite "^(?:/\(S\([^)]+\)\))?(/Report/[^/]+)/?$" $1 break;
    proxy_pass http://daxin_dev_go;
}
