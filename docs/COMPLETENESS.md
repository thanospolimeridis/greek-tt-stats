# Archive completeness review · closed 15 December 2026

The v1.27.0 release closes the review of the TTScore snapshot through **13 December 2026**. Of the 105 results in the final investigation, v1.26.0 recovered 17 and v1.27.0 recovered four. The [remaining 84 source issues](unresolved-source-issues.csv) are documented and excluded from statistics.

This is a fixed record of the review. Some entries describe unfinished play or possible defaults. The number 84 does not measure the shortfall in completed matches. The archive's broader coverage log also includes byes, walkovers, fixture issues and other source conditions.

## Final four recoveries

These results were absent from the singles and doubles tables. Their parent fixtures already included the wins. The release adds three singles and one doubles and leaves every existing result, fixture score, standing and ranking untouched.

| TTScore row | Published result in home order | Evidence and limits |
|---|---|---|
| [105517](https://app.ttscore.io/game-team.php?game=220820&customer=24) | 3–0 | The only ordered deletion preserving the declared score removes the trailing 0–11. The three retained games agree with both player cards. |
| [99953](https://app.ttscore.io/game-team.php?game=214854&customer=24) | 3–0 doubles | The sheet repeats the home player. The only other registered home option played the opening singles. [TTNews](https://ttnews.gr/efoepa/efoepa_ellada/protathlites-pampaides-pagkorasides-oa-xanicn-gas-eleysis-2024/) confirms the group win and names the same pair in the final. The partner in this group match is inferred. |
| [109880](https://app.ttscore.io/game-team.php?game=239262&customer=24) | 3–2 singles | Both players match the earlier A2 and B3 positions. An extra partner field caused the cards to show doubles. This interpretation treats the sixth slot as singles and keeps 109881 as the doubles decider. |
| [112198](https://app.ttscore.io/game-team.php?game=241451&customer=24) | 3–2 | TTScore displays 3–1. Reversing the second game to 12–14 matches all five games reported by [Novasports](https://www.novasports.gr/sport/alla-spor/event/ellada/article/14179476/pingk-pongk-istoriki-anodos-stin-a1-andron-gia-to-ksylokastro/). The other five matches agree throughout. |

## Unresolved source issues

The [register](unresolved-source-issues.csv) lists 68 singles and 16 doubles across 59 events. Each result has one primary reason. The source result ID includes its prefix to distinguish individual draws from team sheets. Fixture IDs are blank for individual draws. The scope column describes the event at the cutoff.

| Reason | Historical | Active | Total |
|---|---:|---:|---:|
| Extra games and multiple possible sequences | 32 | 4 | 36 |
| Missing or disputed doubles partner | 11 | 1 | 12 |
| Undated fixture | 9 | 0 | 9 |
| Game order depends on interpreting a blank | 5 | 0 | 5 |
| Empty slot in a current snapshot | 0 | 4 | 4 |
| Winner and listed player disagree | 4 | 0 | 4 |
| Unidentified lineup | 4 | 0 | 4 |
| Possible default | 4 | 0 | 4 |
| Conflicting accounts | 1 | 1 | 2 |
| Insufficient game points | 2 | 0 | 2 |
| Unfinished score | 2 | 0 | 2 |
| **Total** | **74** | **10** | **84** |

The 84 comprise 75 exclusions in the independent audit ledger and nine singles from two undated fixtures outside that ledger. The two parent fixtures do not add to the count. The four active single-gap cases have plausible repairs, but the events were still open at the cutoff.

The register is documentation only. It has no effect on future imports, scheduling or validation. Later source updates can resolve a case without changing what was known at this cutoff. Raw responses, player cards and investigative working files remain private. See the [audit instructions](OFFLINE_AUDIT.md#historical-recovery-in-v1270) for the exact comparison.
