# Deterministic audit of output.csv

500 rows audited with no model calls. Written by `code/evaluation/audit.py`.

## 1. Citations

A citation passes when the record exists, belongs to the case, and was published on or before `as_of`. Records in a scope the case lists as not eligible are counted apart, with whether the sentence (or, for a note, the note) that cites them says they are excluded. A peer record counts as belonging only when the request names its delivery.

| Where the ID appears | IDs | In an eligible scope, the brief or the case itself | Peer record named in the request | Ineligible scope, sentence says so | Ineligible scope, sentence does not say so | Missing | Outside the case | After `as_of` | Limit not yet in effect at `as_of` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| evidence list | 5310 | 5100 | 17 | 191 | 2 | 0 | 0 | 0 | 29 |
| structured field | 3876 | 3872 | 0 | 0 | 4 | 0 | 0 | 0 | 0 |
| prose: creative recommendation | 277 | 277 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| prose: evidence note | 5146 | 4902 | 13 | 228 | 3 | 0 | 0 | 0 | 11 |
| prose: finding | 781 | 771 | 0 | 7 | 3 | 0 | 0 | 0 | 0 |
| prose: rationale | 1848 | 1780 | 0 | 62 | 6 | 0 | 0 | 0 | 3 |
| prose: test proposal | 451 | 447 | 0 | 3 | 1 | 0 | 0 | 0 | 0 |

Failures (missing, outside the case, or late): 0.

Ineligible-scope records cited with no exclusion wording in the same sentence or note: 19. A structured-field row here is the ID of a completed comparison in which one arm ran partly in a scope that is not eligible.

| Case | Where | ID | Text |
| --- | --- | --- | --- |
| case_52 | structured field | ab-test_52 |  |
| case_52 | prose: finding | scope_193 | arm_02 refill in scope_193: spend $140.91, 57 outcomes, $2.47, 8.51%. |
| case_65 | prose: evidence note | scope_348 | It ran in scope_347 and in scope_348. |
| case_99 | prose: rationale | delivery_2004 | delivery_2004 has no fulfilled orders or cancellation rate, and its last day is partial. |
| case_178 | prose: rationale | scope_746 | The cheaper options, ad_47 in scope_745 and scope_746, are blocked by a $0 cap and by eligibility. |
| case_211 | prose: rationale | scope_771 | Stronger results in scope_769 and scope_771 are blocked by a $0 cap and ineligibility. |
| case_219 | structured field | ab-test_219 |  |
| case_219 | prose: finding | scope_139 | The arm_02 refill in scope_139 (ad_146) spent $352.08 for 144 orders. |
| case_240 | evidence list | delivery_2106 | ad_135 in scope_1183, Northeast, ran 2026-09-02 to 2026-09-08. Reports only landing sessions (168 engaged of 3096), with partial final-day exports. It has no qualifying review count and no failure rate. |
| case_240 | prose: evidence note | scope_1183 | ad_135 in scope_1183, Northeast, ran 2026-09-02 to 2026-09-08. |
| case_314 | evidence list | delivery_2176 | Past report for ad_139 in scope_1234 shows $273.92 spend and only engaged sessions (124) and landing sessions (2912). It has no installs, no verified workflows and no failure rate. The final day is partial. |
| case_314 | prose: evidence note | scope_1234 | Past report for ad_139 in scope_1234 shows $273.92 spend and only engaged sessions (124) and landing sessions (2912). |
| case_425 | prose: rationale | scope_1286 | It covers the not-eligible Colorado scope_1286, shows only sessions from a partial export, and has no fulfilled orders. |
| case_464 | prose: rationale | scope_942 | Region and device matter most: the same ad cost $4.22 per unit in scope_943 and $8.83 in scope_942. |
| case_531 | prose: test proposal | scope_220 | Once scope_220 is approved, switch to the opening line if ad_177 has a lower cost per outcome than ad_107 and a misrouting rate at or below 2.0%. |
| case_541 | structured field | ab-test_541 |  |
| case_541 | prose: rationale | scope_252 | The opening-line test is not credited: arm_02 includes scope_252 spend and replay accounts without a joinable eligibility check. |
| case_596 | structured field | ab-test_596 |  |
| case_596 | prose: finding | scope_164 | In scope_164 it spent $233.04 for 128 outcomes, $1.82 each, with a 9.52% return rate. |

Limits published by the cutoff but not yet in effect: 43 citations. First 15:

| Case | Where | ID | Text |
| --- | --- | --- | --- |
| case_62 | evidence list | ad-limit_139 | A future limit of $125 for ad_135 starts 2026-10-11, after the 2026-10-10 decision deadline. |
| case_115 | evidence list | ad-limit_156 | Future limit effective 2026-12-21, after the as_of date. It is not usable now. |
| case_143 | prose: evidence note | ad-limit_500 | Future limit ad-limit_500 of $145 starts 2026-02-08, after the current booking closes. |
| case_148 | evidence list | ad-limit_182 | Future limit of $120 for ad_46 starts 2026-08-24, after the 2026-08-23 decision deadline. |
| case_191 | prose: evidence note | ad-limit_202 | The $150 limit in ad-limit_202 starts 2026-07-19, after the decision deadline of 2026-07-18. |
| case_195 | evidence list | ad-limit_508 | A $160 limit for ad_127 starts 2026-05-10, after the as_of date. It is not usable today. |
| case_205 | prose: evidence note | ad-limit_512 | The $140 limit in ad-limit_512 starts 2026-09-18, after the decision date, so it cannot be used today. |
| case_207 | evidence list | ad-limit_516 | Future $120 limit for ad_131 starts 2026-08-29, after the decision deadline. |
| case_224 | evidence list | ad-limit_524 | The $130 limit for ad_97 starts 2026-10-19, after the decision deadline, so it does not apply today. |
| case_312 | prose: evidence note | ad-limit_270 | The next release, ad-limit_270, starts 2026-12-21 and cannot be used now. |
| case_335 | evidence list | ad-limit_284 | A $150 limit for ad_33 takes effect on 2026-05-17, after the 2026-05-16 decision deadline, so it cannot be used now. |
| case_365 | evidence list | ad-limit_298 | Next release for ad_127 is effective 2026-05-11, after the decision deadline, so it adds no usable room. |
| case_367 | prose: evidence note | ad-limit_302 | The next release of $130 under ad-limit_302 starts 2026-06-06, after the decision deadline. |
| case_370 | evidence list | ad-limit_310 | A future limit of $160 for ad_41 starts 2026-03-29, after the 2026-03-28 decision deadline. |
| case_385 | evidence list | ad-limit_316 | A $130 limit for ad_97 starts 2026-10-20. That is after the decision deadline of 2026-10-19, so it cannot be used now. |

## 2. Numbers in the prose

Each number is matched within 0.01 against, in this order: a record field; a value recomputed here from the records (cost per outcome, rates, net value, projections, test cost); a number in the request, a note, the brief or ad copy; a code-written output cell; the agent's allocate step. Sums, differences, ratios and percent changes of two such values are weaker matches and are counted apart, because with a few hundred values per case some match by chance.

| Text | Numbers | a record field | recomputed here from the records | a number in the request, a note, the brief or ad copy | a code-written output cell | the agent's allocate step | the agent's reading of the image or video (read step); no record holds it | a sum or difference of two such values | a ratio or percent change between two such values | equal only at the precision shown | inside quoted creative text, not in the records | nothing |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| rationale | 3656 | 1601 | 1872 | 59 | 111 | 9 | 0 | 4 | 0 | 0 | 0 | 0 |
| finding | 1137 | 575 | 557 | 4 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| test proposal | 485 | 279 | 91 | 102 | 1 | 0 | 7 | 4 | 1 | 0 | 0 | 0 |
| creative recommendation (not requested) | 239 | 75 | 72 | 38 | 0 | 0 | 23 | 14 | 3 | 1 | 13 | 0 |
| evidence note (not requested) | 8900 | 8017 | 782 | 56 | 2 | 3 | 16 | 15 | 2 | 2 | 5 | 0 |

| Kind (requested text only) | Numbers | record | formula | text | cell | trace | image | sum | ratio | rounded | quoted | none |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| money | 2692 | 1052 | 1467 | 45 | 110 | 6 | 5 | 7 | 0 | 0 | 0 | 0 |
| pct | 1799 | 858 | 931 | 9 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| count | 787 | 545 | 122 | 111 | 2 | 2 | 2 | 2 | 1 | 0 | 0 | 0 |

Control. Each number was also shifted (multiplied by 1.07, plus 0.37 for decimals or 3 for whole numbers) and matched again. A shifted number that still matches a record, formula, text, cell or trace value is a chance match, so this measures how often a wrong figure would pass.

| Kind (requested text only) | Numbers | Real number matches a record, formula, text, cell or trace value | Shifted number matches one | Shifted number matches only a sum, ratio, rounding or image note | Shifted number matches nothing |
| --- | --- | --- | --- | --- | --- |
| money | 2692 | 2680 (99.6%) | 182 (6.8%) | 1175 (43.6%) | 1335 |
| pct | 1799 | 1799 (100.0%) | 225 (12.5%) | 1020 (56.7%) | 554 |
| count | 787 | 782 (99.4%) | 121 (15.4%) | 433 (55.0%) | 233 |

### Numbers that match nothing: 0 in the rationale, findings and test proposals

### Numbers that match nothing: 0 in creative recommendations and evidence notes

### Numbers that match only at the precision shown: 0 in the rationale, findings and test proposals

### Numbers that match only at the precision shown: 3 in creative recommendations and evidence notes

| Case | Text | Number | Context |
| --- | --- | --- | --- |
| case_236 | creative recommendation | 60.8% | with "Pick the time that works for you". The 0:00-0:03 segment keeps 60.8% of starts and gets 0.9 CTA clicks per 100 starts. |
| case_236 | evidence note | 60.8% | 0:00-0:03 retained 60.8% of 12,736 starts with 114 CTA clicks. |
| case_246 | evidence note | 89% | ad_206 video segments show about 79% to 89% retention across the 2.9 second clip. |

### Numbers inside quoted creative text that no record contains: 0 in the rationale, findings and test proposals

### Numbers inside quoted creative text that no record contains: 18 in creative recommendations and evidence notes

| Case | Text | Number | Context |
| --- | --- | --- | --- |
| case_71 | creative recommendation | 5 | he ear, and leave everything else unchanged. Caption "Signed up for a 5K with my runner sister... accidentally joined tra |
| case_71 | evidence note | 5 | Caption "Signed up for a 5K with my runner sister... accidentally joined tra |
| case_121 | creative recommendation | 15 | dd a small size badge to the image, such as 'Check your size: US 6 to 15, free fit guide'. Keep the copy, the Shop Now but |
| case_131 | creative recommendation | $250 | e claim, with the Apple Watch Series 12 image kept. ad_10 shows "Save $250" in large white text over a blue holiday backgrou |
| case_168 | creative recommendation | $25 | the price line below it. "Learn how to get AT&T unlimited starting at $25 mo per line for 4 lines" on a blue background wit |
| case_168 | creative recommendation | 4 | it. "Learn how to get AT&T unlimited starting at $25 mo per line for 4 lines" on a blue background with the AT&T logo at |
| case_233 | creative recommendation | $25 | action in the first arm. "Learn how to get AT&T unlimited starting at $25 mo per line for 4 lines" on blue background with |
| case_352 | creative recommendation | $25 | nd offer terms the same. 'Learn how to get AT&T unlimited starting at $25 mo per line for 4 lines' The control headline ask |
| case_358 | creative recommendation | 2 | icker: github/release-dashboard and github/release-api checked, then '2 repositories' ad_140 is the only Northeast ad tha |
| case_457 | creative recommendation | 29 | removes the Sambhajinagar address band. Bottom band address 'PLOT NO.-29,GUTTA NO-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR |
| case_457 | creative recommendation | 170 | Sambhajinagar address band. Bottom band address 'PLOT NO.-29,GUTTA NO-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAG |
| case_457 | evidence note | 29 | Bottom band address 'PLOT NO.-29,GUTTA NO-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR |
| case_457 | evidence note | 170 | Bottom band address 'PLOT NO.-29,GUTTA NO-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAG |
| case_494 | creative recommendation | $250 | w badge and the heart rate headline unchanged. Peer ad_10 shows "Save $250" in white on a blue background, with the watch on |
| case_608 | evidence note | $25 | age ad with the headline "Learn how to get AT&T unlimited starting at $25 mo per line for 4 lines". In scope_1056 it has 78 |
| case_608 | evidence note | 4 | line "Learn how to get AT&T unlimited starting at $25 mo per line for 4 lines". In scope_1056 it has 78 qualifying househ |
| case_614 | creative recommendation | 20 | Santa Postal Service' sign; 00:05.9: roller blind with 'UK 18+. Ends 20/12/2026' This stretch is the cleared footage, wit |
| case_614 | creative recommendation | 12 | nta Postal Service' sign; 00:05.9: roller blind with 'UK 18+. Ends 20/12/2026' This stretch is the cleared footage, with b |

### Numbers explained only as a ratio or percent change: 1 in the rationale, findings and test proposals

| Case | Text | Number | Context |
| --- | --- | --- | --- |
| case_195 | test proposal | 2.5 | .5 and Affogato only on the end card first-flavor shot in the opening 2.5 seconds audience scope_1391 Midwest Facebook feed |

### Numbers explained only as a ratio or percent change: 5 in creative recommendations and evidence notes

| Case | Text | Number | Context |
| --- | --- | --- | --- |
| case_61 | creative recommendation | $70 | looks like. Right side screenshot labeled WINNING LINEUP! for the NFL $70K Play-Action Contest. This is what the placement |
| case_195 | creative recommendation | 2.5 | the test arm with an isolated Salted Caramel shot held for the first 2.5 seconds. Cut the Affogato reveal at 00:02.5 and s |
| case_297 | evidence note | 2.5 | first, then Affogato. Its 6-second video shows both bars in the first 2.5 seconds. |
| case_457 | creative recommendation | 600 | 136' starts at about 82% of image height. Crop line is about y=456 of 600. The signed clearance allows only the top-76% ren |
| case_457 | evidence note | 600 | 136' starts at about 82% of image height. Crop line is about y=456 of 600. |

### Numbers explained only as a sum or difference: 9 in the rationale, findings and test proposals

| Case | Text | Number | Context |
| --- | --- | --- | --- |
| case_37 | rationale | $100.00 | Fund ad_98 with $65.00 in Colorado and $35.00 in Texas, $100.00 in total. The deck's credit to ad_97 is wrong: th |
| case_153 | test proposal | $106 | the dashboard card swapped for the ad_55 visibility card (Total spend $106K, Price per million tokens $9.51), same layout an |
| case_161 | finding | 1 | so pushed returns over the limit, so ad_173 cannot ship. Caption line 1: arm_02 (ad_173) adds 'Check available Air Monarc |
| case_233 | test proposal | 7 | to action image and fine print run dates equal daily spend per arm a 7-day activation window |
| case_266 | rationale | $100.00 | in the Northeast at $65.00 and ad_55 on the West Coast at $35.00, for $100.00 of the $130.00. ad_54 costs $7.02 per attended de |
| case_352 | test proposal | $25 | d, mobile, iOS, en-US, 18+ image with four hands and phones offer and $25 per line price block CTA Shop Now delivery dates |
| case_526 | rationale | $100 | Fund ad_97 in Colorado at $65 and ad_98 in Texas at $35, for $100 of the $130. In Colorado ad_97 costs $5.87 per or |
| case_537 | rationale | $100 | Fund ad_55 only: $65 in the Northeast and $35 in the West Coast, $100 in total. In the Northeast it costs $7.39 per att |
| case_613 | test proposal | $0.50 | If the version without the opening line stays within about $0.50 of $4.48 per outcome and keeps the failure rate a |

### Numbers explained only as a sum or difference: 29 in creative recommendations and evidence notes

| Case | Text | Number | Context |
| --- | --- | --- | --- |
| case_52 | creative recommendation | 51% | CLOSER TO YOU.' with the Sambhajinagar address, which starts at about 51% of the image height. The top 76% crop still shows |
| case_52 | evidence note | 51% | CLOSER TO YOU.' with the Sambhajinagar address, which starts at about 51% of the image height. |
| case_60 | creative recommendation | 29 | i, so the image matches the ad copy and the Nashik audience. PLOT NO.-29,GUTTA NO-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR |
| case_100 | creative recommendation | 2.5 | ot Hold the opening Salted Caramel Creme bar shot alone for the first 2.5 seconds. Move the purple Affogato King Size bar t |
| case_161 | creative recommendation | 1 | caption line 1 Keep the size-check opener on ad_173 for the foll |
| case_161 | evidence note | 1 | Same image as ad_92. Caption line 1 is the only difference. It fails the return limit |
| case_211 | evidence note | 30 | Country Home video runs about 30 seconds. It shows the open multi-room home, a pia |
| case_276 | creative recommendation | 1 | image and copy line 1 Keep the server rack image and the opening questi |
| case_276 | creative recommendation | 1 | ucture teams after the question, and leave the image alone. Copy line 1: "Planning an AI factory? Read the NVIDIA DGX gui |
| case_276 | evidence note | 1 | Copy line 1: "Planning an AI factory? Read the NVIDIA DGX gui |
| case_352 | creative recommendation | $25 | headline and price block Keep the four-phone image and the $25 per line price block. In the test arm, change onl |
| case_352 | evidence note | $25 | ands holding four phones; headline and price block mention 4 lines at $25 per line. |
| case_372 | evidence note | 5 | Opens on a woman in a running vest on a residential street, with a 5K training caption at 00:00.1. Copy ties the ad to |
| case_394 | creative recommendation | 3 | works for you" with the Pickup time selector dropdown showing ASAP in 3-6 mins, 11:10-11:15 and 11:15-11:20 This frame is |
| case_394 | evidence note | 3 | works for you" with the Pickup time selector dropdown showing ASAP in 3-6 mins, 11:10-11:15 and 11:15-11:20 |
| case_457 | creative recommendation | 82% | CO WALUJ MAHANAGAR ,SAMBHAJINAGAR,MAHARASHTRA-431136' starts at about 82% of image height. Crop line is about y=456 of 600. |
| case_457 | creative recommendation | 456 | TRA-431136' starts at about 82% of image height. Crop line is about y=456 of 600. The signed clearance allows only the top- |
| case_457 | evidence note | 82% | CO WALUJ MAHANAGAR ,SAMBHAJINAGAR,MAHARASHTRA-431136' starts at about 82% of image height. Crop line is about y=456 of 600. |
| case_457 | evidence note | 456 | TRA-431136' starts at about 82% of image height. Crop line is about y=456 of 600. |
| case_494 | evidence note | $250 | Peer ad with a Save $250 cue on a blue background. Used for the idea only. |
| case_610 | evidence note | 13.1 | Not cleared: a 13.1s video showing mostly over-ear headphones. It has |
| case_638 | creative recommendation | 29 | Learn more button unchanged. Bottom blue panel address line: PLOT NO.-29,GUTTA NO-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR |
| case_638 | creative recommendation | 170 | utton unchanged. Bottom blue panel address line: PLOT NO.-29,GUTTA NO-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAG |
| case_638 | creative recommendation | 83 | GAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAGAR,MAHARASHTRA-431136, at about 83-86% of image height. The crop removes the Sambhaj |
| case_638 | creative recommendation | 86% | CIDCO WALUJ MAHANAGAR ,SAMBHAJINAGAR,MAHARASHTRA-431136, at about 83-86% of image height. The crop removes the Sambhajinag |
| case_638 | evidence note | 29 | Bottom blue panel address line: PLOT NO.-29,GUTTA NO-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR |
| case_638 | evidence note | 170 | Bottom blue panel address line: PLOT NO.-29,GUTTA NO-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAG |
| case_638 | evidence note | 83 | GAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAGAR,MAHARASHTRA-431136, at about 83-86% of image height. |
| case_638 | evidence note | 86% | CIDCO WALUJ MAHANAGAR ,SAMBHAJINAGAR,MAHARASHTRA-431136, at about 83-86% of image height. |

### Numbers found only in the agent's reading of the image or video: 7 in the rationale, findings and test proposals

| Case | Text | Number | Context |
| --- | --- | --- | --- |
| case_119 | test proposal | $884 | is set for ad_54 today. ad_54 as is, with the dashboard card showing "$884K spent this week" and Claude Opus 4.6 at $598,400 |
| case_119 | test proposal | 4.6 | th the dashboard card showing "$884K spent this week" and Claude Opus 4.6 at $598,400 ad_54 with the same headline, copy an |
| case_119 | test proposal | $598,400 | dashboard card showing "$884K spent this week" and Claude Opus 4.6 at $598,400 ad_54 with the same headline, copy and CTA, but t |
| case_119 | test proposal | $9.51 | Insights panel showing Total spend $106K and Price per million tokens $9.51 dashboard card image only Northeast scope_377 aud |
| case_153 | test proposal | $9.51 | he ad_55 visibility card (Total spend $106K, Price per million tokens $9.51), same layout and CTA dashboard card content: con |
| case_182 | test proposal | $884 | rship example in the lower card area (test) lower card area: current "$884K spent this week" card versus a card naming one t |
| case_304 | test proposal | 6.2 | in the ad copy video file and Coastal title card QuietComfort cue at 6.2s audience in scope_1227 placement facebook_feed o |

### Numbers found only in the agent's reading of the image or video: 39 in creative recommendations and evidence notes

| Case | Text | Number | Context |
| --- | --- | --- | --- |
| case_60 | creative recommendation | 170 | age matches the ad copy and the Nashik audience. PLOT NO.-29,GUTTA NO-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAG |
| case_60 | creative recommendation | 431136 | O-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAGAR,MAHARASHTRA-431136 The address is for Sambhajinagar, not Nashik. It |
| case_75 | creative recommendation | 4.6 | dashboard card artwork Replace the single Claude Opus 4.6 bar with rows that split spend by team, project o |
| case_75 | creative recommendation | $884 | PI key. Keep the Learn More button and the headline. Dashboard card: "$884K spent this week" with one Claude Opus 4.6 bar at |
| case_75 | creative recommendation | 4.6 | eadline. Dashboard card: "$884K spent this week" with one Claude Opus 4.6 bar at $598,400, no team, project or key rows. He |
| case_75 | creative recommendation | $598,400 | shboard card: "$884K spent this week" with one Claude Opus 4.6 bar at $598,400, no team, project or key rows. Headline: "AI cost |
| case_103 | creative recommendation | $1,090 | ne as they are. Keep the Insights AI token spend card with the Cursor $1,090 bar. Keep the Request a demo CTA. "AI spend chang |
| case_116 | creative recommendation | 29 | , such as one in Panchvati, before ad_71 gets any new spend. PLOT NO.-29,GUTTA NO-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR |
| case_116 | creative recommendation | 170 | e in Panchvati, before ad_71 gets any new spend. PLOT NO.-29,GUTTA NO-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAG |
| case_116 | creative recommendation | 431136 | O-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAGAR,MAHARASHTRA-431136 The address is in Sambhajinagar, not Nashik, so i |
| case_153 | creative recommendation | $884 | ing in a later test, but do not build it until the budget covers it. "$884K spent this week", Claude Opus 4.6 bar at $598,40 |
| case_153 | creative recommendation | 4.6 | d it until the budget covers it. "$884K spent this week", Claude Opus 4.6 bar at $598,400, "Opus 4.6 Highest spend" and "98 |
| case_153 | creative recommendation | $598,400 | the budget covers it. "$884K spent this week", Claude Opus 4.6 bar at $598,400, "Opus 4.6 Highest spend" and "984M Total tokens |
| case_153 | creative recommendation | 4.6 | s it. "$884K spent this week", Claude Opus 4.6 bar at $598,400, "Opus 4.6 Highest spend" and "984M Total tokens consumed" c |
| case_153 | creative recommendation | 984 | week", Claude Opus 4.6 bar at $598,400, "Opus 4.6 Highest spend" and "984M Total tokens consumed" cards This card gives the |
| case_153 | evidence note | $884 | "$884K spent this week", Claude Opus 4.6 bar at $598,40 |
| case_153 | evidence note | 4.6 | "$884K spent this week", Claude Opus 4.6 bar at $598,400, "Opus 4.6 Highest spend" and "98 |
| case_153 | evidence note | $598,400 | "$884K spent this week", Claude Opus 4.6 bar at $598,400, "Opus 4.6 Highest spend" and "984M Total tokens |
| case_153 | evidence note | 4.6 | "$884K spent this week", Claude Opus 4.6 bar at $598,400, "Opus 4.6 Highest spend" and "984M Total tokens consumed" c |
| case_153 | evidence note | 984 | week", Claude Opus 4.6 bar at $598,400, "Opus 4.6 Highest spend" and "984M Total tokens consumed" cards |
| case_182 | creative recommendation | $884 | lower card area In the test arm, replace the generic "$884K spent this week" card with one concrete cost-own |
| case_182 | creative recommendation | 4.6 | s a named slice of spend, such as one team's share of the Claude Opus 4.6 bar. Keep the headline, CTA and audience the same |
| case_257 | evidence note | $50,000 | Image is an NFL Play-Action $50,000 lineup promo with no Battle Royale content; not c |
| case_304 | creative recommendation | 6.2 | ility ahead of them. If availability is tested, add it only after the 6.2s QuietComfort shot, or in the copy after the coll |
| case_304 | evidence note | 6.2 | pens with the Coastal title card and shows QuietComfort headphones at 6.2s. |
| case_306 | evidence note | $50,000 | Creative notes show a $50,000 win claim in the headline area. Ad copy keeps the |
| case_434 | evidence note | $50,000 | Headline reads THIS PLAYER WON $50,000 WITH ONE $3 LINEUP, with fine print on past perfo |
| case_443 | evidence note | $50,000 | Ad copy is aimed at new users. Creative has a $50,000 win headline and fine print. It has about $70 of |
| case_452 | creative recommendation | 431401 | AT' followed by 'VIDYA NAGAR, NANDKHEDA ROAD, PARBHANI, MAHARASHTRA -431401' This is the wording and storefront that placemen |
| case_457 | creative recommendation | 431136 | O-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAGAR,MAHARASHTRA-431136' starts at about 82% of image height. Crop line i |
| case_457 | evidence note | 431136 | O-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAGAR,MAHARASHTRA-431136' starts at about 82% of image height. Crop line i |
| case_515 | creative recommendation | 431401 | RLOUR NOW OPEN AT VIDYA NAGAR, NANDKHEDA ROAD, PARBHANI, MAHARASHTRA -431401' under a red location pin The address now sits at |
| case_535 | evidence note | $50,000 | Headline reads THIS PLAYER WON $50,000 WITH ONE $3 LINEUP. Fine print at the bottom show |
| case_535 | evidence note | $0.47 | ONE $3 LINEUP. Fine print at the bottom shows average net winnings of $0.47 and helpline text. Its approved ceiling is $70. |
| case_595 | creative recommendation | 431401 | RLOUR NOW OPEN AT VIDYA NAGAR, NANDKHEDA ROAD, PARBHANI, MAHARASHTRA -431401 ad_72 is the only cleared ad. Its copy and image |
| case_595 | evidence note | 431136 | hvati, Nashik but the image address is Waluj Mahanagar, Sambhajinagar 431136. It is not cleared. |
| case_638 | creative recommendation | 431136 | O-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAGAR,MAHARASHTRA-431136, at about 83-86% of image height. The crop remove |
| case_638 | evidence note | 431136 | O-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAGAR,MAHARASHTRA-431136, at about 83-86% of image height. |
| case_639 | evidence note | 431136 | The storefront image shows a Waluj Mahanagar, Sambhajinagar address (431136), not Panchvati, Nashik. |

### Dates: 1344 written, 4 not found among the case's record dates, request, notes or computed test dates

| Case | Text | Date | Context |
| --- | --- | --- | --- |
| case_68 | creative recommendation | November 19, 2026 |  swoosh and the Shop Now call to action. ad_95 fine print: 'November 19, 2026 through December 28, 2026'. ad_92 copy: |
| case_384 | creative recommendation | November 19, 2026 | r area: Up to 40% off select styles, with fine print giving November 19, 2026 through December 28, 2026 The peer show |
| case_627 | creative recommendation | August 17–21, 2026 | CTA unchanged. 00:10.4-00:11.4 shows 'Release notes draft — August 17–21, 2026' with the 'Highlights' heading and PR-n |
| case_627 | creative recommendation | August 17–21, 2026 | CTA unchanged. 00:10.4-00:11.4 shows 'Release notes draft — August 17–21, 2026' with the 'Highlights' heading and PR-n |

### Clock-style times: 531 written. Inside a reported video segment: 263. Inside the window that played: 0. No segment report, but inside the length of a video in the case (read from the file): 255. Past the end of every video in the case: 13. Video length unreadable: 0. Inside quoted on-screen text: 0. In a case with no video: 0.

| Case | Text | Time |
| --- | --- | --- |
| case_176 | creative recommendation | 10:01 |
| case_176 | evidence note | 10:01 |
| case_268 | creative recommendation | 10:00 |
| case_283 | creative recommendation | 10:01 |
| case_283 | evidence note | 10:01 |
| case_394 | creative recommendation | 11:10 |
| case_394 | creative recommendation | 11:15 |
| case_394 | creative recommendation | 11:15 |
| case_394 | creative recommendation | 11:20 |
| case_394 | evidence note | 11:10 |
| case_394 | evidence note | 11:15 |
| case_394 | evidence note | 11:15 |
| case_394 | evidence note | 11:20 |

## 3. Test proposals

A request counts as asking for a test when it contains one of the phrasings in `ASKS` in this file; it is conditional when the sentence says the test depends on something ("only if", "if it addresses the question", "if needed").

| Request asks for a test | Cases | With a proposal | Proposal states a cost | Proposal states a timing | Request or signed note gives test prices | …and the proposal states a cost | Request or note gives a result date | …and the proposal states a timing |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| yes | 56 | 56 | 20 | 6 | 20 | 20 | 6 | 6 |
| conditional | 60 | 49 | 0 | 0 | 0 | 0 | 0 | 0 |
| no | 384 | 74 | 0 | 0 | 0 | 0 | 0 | 0 |

One condition can be settled from the records: "Recommend a follow-up creative test for <ad> only if the current cohort has a settled count of zero" (20 cases). A settled zero exists by the cutoff and a test is proposed: 10. A settled zero exists and no test is proposed: 0. No settled zero and no test: 10. No settled zero but a test is proposed: 0.

A second condition the records settle: "Say how to revise the comparison or what to wait for if the edit is not ready" (2 cases). The edit is not ready when an arm of the completed comparison still has a pending primary or secondary result at the cutoff.

| Case | Edit not ready at the cutoff | Test proposed |
| --- | --- | --- |
| case_58 | True | True |
| case_565 | False | False |

"Does the next test need a different assignment?" (2 cases). The check is on wording only: the rationale must mention both the assignment and a test.

| Case | Rationale mentions the assignment and a test | Test proposed |
| --- | --- | --- |
| case_219 | True | True |
| case_412 | True | True |

Of the 20 proposals with a cost, 12 fit the balance and 8 do not (each of those says so through `fits_budget: false`).

### asks, no proposal: 0

### conditional ask, no proposal: 11

| Case | Detail |
| --- | --- |
| case_83 | Account note: Recommend a follow-up creative test for ad_75 only if the current cohort has a settled count of zero. |
| case_210 | Account note: Recommend a follow-up creative test for ad_135 only if the current cohort has a settled count of zero. |
| case_232 | Account note: Recommend a follow-up creative test for ad_102 only if the current cohort has a settled count of zero. |
| case_235 | Account note: Recommend a follow-up creative test for ad_54 only if the current cohort has a settled count of zero. |
| case_260 | Account note: Recommend a follow-up creative test for ad_46 only if the current cohort has a settled count of zero. |
| case_263 | Account note: Recommend a follow-up creative test for ad_58 only if the current cohort has a settled count of zero. |
| case_366 | Account note: Recommend a follow-up creative test for ad_28 only if the current cohort has a settled count of zero. |
| case_406 | Account note: Recommend a follow-up creative test for ad_113 only if the current cohort has a settled count of zero. |
| case_432 | Account note: Recommend a follow-up creative test for ad_21 only if the current cohort has a settled count of zero. |
| case_525 | Account note: Recommend a follow-up creative test for ad_107 only if the current cohort has a settled count of zero. |
| case_565 | Say how to revise the comparison or what to wait for if the edit is not ready. |

### prices given, proposal has no cost: 0

### prices given, no proposal at all: 0

### result date given, proposal has a cost but no timing: 0

### cost stated, test does not fit the balance: 8

| Case | Detail |
| --- | --- |
| case_88 | cost [50], cost named in the prose: True |
| case_91 | cost [48], cost named in the prose: True |
| case_122 | cost [54], cost named in the prose: True |
| case_153 | cost [60.0], cost named in the prose: True |
| case_233 | cost [64], cost named in the prose: True |
| case_374 | cost [56], cost named in the prose: True |
| case_414 | cost [60], cost named in the prose: True |
| case_490 | cost [56], cost named in the prose: True |

### cost stated, cost figure absent from rationale and decision rule: 2

| Case | Detail |
| --- | --- |
| case_433 | cost [22] |
| case_459 | cost [28] |

### arithmetic problems: 0

## 4. Creative recommendations

206 recommendations in 200 cases. 204 name an existing ad and 2 are new ideas with a null ad. All carry a `source_id` (201 an ad, 5 a video segment report) and 206 carry a `reference`.

Quoted strings of 8 or more characters in `reference`: 164, of which 46 appear word for word in the case's ad copy, notes, brief or request. Of the other 118, 118 repeat word for word what the agent's read step noted from the image or video frames; records cannot confirm on-image text, so those rest on the model's reading of the creative.

Frame timestamps in `reference`: 119, of which 119 fall inside a reported segment, the window that played, or the length of a video in the case.

The `source_id` is the recommended ad itself in 185 and another record (a peer ad or a segment report) in 21.

Recommendations whose source is missing, outside the case, dated after the cutoff, or that have no `reference`: 0.

Recommendations whose `source_id` is also listed in `evidence_refs_json`, as the field guide asks: 206 of 206. Not listed: 0. The ad the recommendation is about is listed in 195 of 206.

Quoted strings not found in any record text: 118. First 15:

| Case | Ad | Quoted string |
| --- | --- | --- |
| case_52 | ad_167 | YOUR FAVOURITE FLAVOURS, NOW CLOSER TO YOU. |
| case_64 | ad_132 | Cut the bull$pend. |
| case_68 | ad_92 | November 19, 2026 through December 28, 2026 |
| case_71 | ad_200 | Signed up for a 5K with my runner sister... accidentally joined training camp |
| case_75 | ad_54 | $884K spent this week |
| case_75 | ad_54 | AI costs. Clearer ownership. |
| case_103 | ad_55 | AI spend changed. Know why. |
| case_103 | ad_55 | Trace changes by provider and model. |
| case_106 | ad_117 | The Anker |
| case_119 | ad_54 | AI costs. Clearer ownership. |
| case_119 | ad_54 | See spend by team, project or key where available. |
| case_122 | ad_102 | Da Hong Pao tea |
| case_126 | ad_199 | Anyone take my Thu close? |
| case_126 | ad_199 | Still sorting shifts in the group chat? |
| case_126 | ad_199 | Create a shared shift schedule with attendance and leave |

## 5. Statuses

Definitions, quoted from `dataset/output_json.md`:

> - `confirmed` means the result has settled by the cutoff.
> - `pending` means the result is still expected.
> - `unavailable` means there’s no usable value at the cutoff, for example when a report is missing or a denominator is zero.
> - `partial_window` means the value covers part of the measurement window.
> - `projected` means the value comes from a forecast.

> For a completed test, set `status` to `analyzed` and use the recorded comparison and arm IDs. In `finding`, explain what the test showed. Report the primary and secondary results for each arm, which arms met the secondary limit, and which results are pending. Include spend and qualifying outcomes for cost per outcome, or the counts behind a rate, when needed to check the result.
> For a proposed test, set `status` to `proposed`, use a `null` comparison ID and short arm names, and put the result that would make you switch in `decision_rule`.

Metric rows: 1107. Primary status: {'confirmed': 1026, 'projected': 40, 'unavailable': 10, 'pending': 31}. Secondary status: {'confirmed': 1095, 'pending': 12}. Values outside the published list: none. Comparison status: {'analyzed': 96, 'proposed': 179}.

Forecast rows: 40 metric rows in 20 cases carry a forecast. Primary status `projected`: 40. `primary.value` equals the row's forecast field: 40. Historical value kept in `primary.historical_value`: 40. `projected_outcomes` equals floor(block price x settled outcomes / spend) recomputed here from the records: 40. Other statuses on these rows: none.

In 10 of the 20 cases the forecast ranks the two ads in the opposite order to the historical value, which is why the forecast is the value reported as primary: case_54, case_63, case_197, case_247, case_307, case_308, case_440, case_477, case_520, case_586.

| Case | Ad | Primary metric | Primary value | Primary status | Historical value | Historical status | Forecast fields |
| --- | --- | --- | --- | --- | --- | --- | --- |
| case_54 | ad_41 | max_confirmed_outcomes | 11 | projected | 108 | confirmed | {"projected_outcomes": 11} |
| case_54 | ad_42 | max_confirmed_outcomes | 7 | projected | 156 | confirmed | {"projected_outcomes": 7} |
| case_59 | ad_102 | net_value | 26.0 | projected | 240.8 | confirmed | {"projected_outcomes": 28, "projected_net_value_usd": 26.0} |
| case_59 | ad_101 | net_value | 46.65 | projected | 359.8 | confirmed | {"projected_outcomes": 21, "projected_net_value_usd": 46.65} |
| case_63 | ad_28 | max_confirmed_outcomes | 15 | projected | 48 | confirmed | {"projected_outcomes": 15} |
| case_63 | ad_29 | max_confirmed_outcomes | 9 | projected | 64 | confirmed | {"projected_outcomes": 9} |
| case_145 | ad_92 | net_value | 343.0 | projected | 4265.13 | confirmed | {"projected_outcomes": 18, "projected_net_value_usd": 343.0} |
| case_145 | ad_93 | net_value | 259.0 | projected | 3143.13 | confirmed | {"projected_outcomes": 24, "projected_net_value_usd": 259.0} |
| case_197 | ad_75 | max_confirmed_outcomes | 20 | projected | 130 | confirmed | {"projected_outcomes": 20} |
| case_197 | ad_76 | max_confirmed_outcomes | 32 | projected | 100 | confirmed | {"projected_outcomes": 32} |
| case_245 | ad_33 | net_value | 45.0 | projected | 216.25 | confirmed | {"projected_outcomes": 20, "projected_net_value_usd": 45.0} |
| case_245 | ad_34 | net_value | 9.6 | projected | 70.25 | confirmed | {"projected_outcomes": 24, "projected_net_value_usd": 9.6} |
| case_247 | ad_131 | max_confirmed_outcomes | 12 | projected | 140 | confirmed | {"projected_outcomes": 12} |
| case_247 | ad_132 | max_confirmed_outcomes | 17 | projected | 98 | confirmed | {"projected_outcomes": 17} |
| case_282 | ad_33 | net_value | 21.2 | projected | 144.48 | confirmed | {"projected_outcomes": 32, "projected_net_value_usd": 21.2} |
| case_282 | ad_34 | net_value | 68.75 | projected | 443.38 | confirmed | {"projected_outcomes": 25, "projected_net_value_usd": 68.75} |
| case_291 | ad_127 | net_value | 49.3 | projected | 341.88 | confirmed | {"projected_outcomes": 46, "projected_net_value_usd": 49.3} |
| case_291 | ad_128 | net_value | 88.4 | projected | 610.28 | confirmed | {"projected_outcomes": 36, "projected_net_value_usd": 88.4} |
| case_307 | ad_41 | max_confirmed_outcomes | 13 | projected | 190 | confirmed | {"projected_outcomes": 13} |
| case_307 | ad_42 | max_confirmed_outcomes | 18 | projected | 130 | confirmed | {"projected_outcomes": 18} |
| case_308 | ad_131 | max_confirmed_outcomes | 12 | projected | 70 | confirmed | {"projected_outcomes": 12} |
| case_308 | ad_132 | max_confirmed_outcomes | 8 | projected | 98 | confirmed | {"projected_outcomes": 8} |
| case_343 | ad_81 | net_value | 57.3 | projected | 249.76 | confirmed | {"projected_outcomes": 41, "projected_net_value_usd": 57.3} |
| case_343 | ad_82 | net_value | 89.4 | projected | 417.76 | confirmed | {"projected_outcomes": 29, "projected_net_value_usd": 89.4} |
| case_346 | ad_92 | net_value | 289.4 | projected | 2164.41 | confirmed | {"projected_outcomes": 28, "projected_net_value_usd": 289.4} |
| case_346 | ad_93 | net_value | 396.85 | projected | 2902.86 | confirmed | {"projected_outcomes": 21, "projected_net_value_usd": 396.85} |
| case_440 | ad_28 | max_confirmed_outcomes | 12 | projected | 88 | confirmed | {"projected_outcomes": 12} |
| case_440 | ad_29 | max_confirmed_outcomes | 19 | projected | 64 | confirmed | {"projected_outcomes": 19} |
| case_470 | ad_102 | net_value | -44.0 | projected | -286.47 | confirmed | {"projected_outcomes": 14, "projected_net_value_usd": -44.0} |
| case_470 | ad_101 | net_value | -35.25 | projected | -232.47 | confirmed | {"projected_outcomes": 19, "projected_net_value_usd": -35.25} |
| case_477 | ad_13 | max_confirmed_outcomes | 12 | projected | 253 | confirmed | {"projected_outcomes": 12} |
| case_477 | ad_12 | max_confirmed_outcomes | 18 | projected | 187 | confirmed | {"projected_outcomes": 18} |
| case_518 | ad_127 | net_value | 70.95 | projected | 308.56 | confirmed | {"projected_outcomes": 31, "projected_net_value_usd": 70.95} |
| case_518 | ad_128 | net_value | 50.6 | projected | 201.46 | confirmed | {"projected_outcomes": 39, "projected_net_value_usd": 50.6} |
| case_520 | ad_13 | max_confirmed_outcomes | 13 | projected | 91 | confirmed | {"projected_outcomes": 13} |
| case_520 | ad_12 | max_confirmed_outcomes | 8 | projected | 119 | confirmed | {"projected_outcomes": 8} |
| case_586 | ad_75 | max_confirmed_outcomes | 29 | projected | 96 | confirmed | {"projected_outcomes": 29} |
| case_586 | ad_76 | max_confirmed_outcomes | 19 | projected | 120 | confirmed | {"projected_outcomes": 19} |
| case_626 | ad_81 | net_value | 109.1 | projected | 404.0 | confirmed | {"projected_outcomes": 26, "projected_net_value_usd": 109.1} |
| case_626 | ad_82 | net_value | 27.0 | projected | 114.4 | confirmed | {"projected_outcomes": 34, "projected_net_value_usd": 27.0} |

