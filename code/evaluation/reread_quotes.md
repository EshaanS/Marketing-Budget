# Blind re-read of on-image quotes

118 quoted strings in `creative_recommendations_json` are held by no record; the agent's read step (`claude-sonnet-5-5`) took them from an image or a video frame. They sit on 56 distinct creatives or frame sets. Each was sent to `claude-opus-5-5` (effort medium) with an instruction to transcribe the visible text. The model was not shown the quote; code compared it with the transcript afterwards, ignoring letter case and punctuation.

- **Calls:** 58 of 58, cost $1.2851 (97,564 input and 44,744 output tokens). 2 of the calls took a second look, at other frames, for a quote not found in the first frames.
- **Quotes checked:** 118 of 118.

## Result

| Outcome by code | Quotes |
|---|---|
| Quote is in the transcript of one image or frame | 117 |
| Quote is in the transcript, split across frames | 0 |
| Same letters, spacing differs | 1 |
| Close but not the same (similarity 0.90 or more) | 0 |
| Not found in the transcript | 0 |

Found only in the follow-up frames (the agent's note gave one time for the text and the recommendation another): case_533 ad_41 'Switchers'.

## Quotes the transcript does not contain word for word

"Not found" can mean a misread quote, or text that is on screen between the frames that were sent. The last column is a verdict reached by looking at the saved frames, from `reread_review.json`.

| Case | Ad | Quote in the output | Outcome | Closest text in the transcript | Verdict by eye |
|---|---|---|---|---|---|
| case_315 | ad_117 | Being along | spacing differs (0.96) | being a long | Misread. The frames at 00:00.1 and 00:00.5 read "Being a long". |

## All quotes

| Case | Ad | Media | Quote | Outcome |
|---|---|---|---|---|
| case_52 | ad_71 | image | YOUR FAVOURITE FLAVOURS, NOW CLOSER TO YOU. | exact |
| case_64 | ad_131 | image | Cut the bull$pend. | exact |
| case_68 | ad_95 | image | November 19, 2026 through December 28, 2026 | exact |
| case_71 | ad_200 | video | Signed up for a 5K with my runner sister... accidentally joined training camp | exact |
| case_75 | ad_54 | image | $884K spent this week | exact |
| case_75 | ad_54 | image | AI costs. Clearer ownership. | exact |
| case_103 | ad_55 | image | AI spend changed. Know why. | exact |
| case_103 | ad_55 | image | Trace changes by provider and model. | exact |
| case_106 | ad_122 | image | The Anker | exact |
| case_119 | ad_54 | image | AI costs. Clearer ownership. | exact |
| case_119 | ad_54 | image | See spend by team, project or key where available. | exact |
| case_122 | ad_102 | image | Da Hong Pao tea | exact |
| case_126 | ad_199 | video | Anyone take my Thu close? | exact |
| case_126 | ad_199 | video | Still sorting shifts in the group chat? | exact |
| case_126 | ad_199 | video | Create a shared shift schedule with attendance and leave | exact |
| case_127 | ad_196 | video | Same phones. New plan. | exact |
| case_131 | ad_10 | image | Save $250 | exact |
| case_138 | ad_21 | video | Send a free gift secretly | exact |
| case_143 | ad_113 | video | Build what you need with Lovable | exact |
| case_153 | ad_54 | image | $884K spent this week | exact |
| case_153 | ad_54 | image | Opus 4.6 Highest spend | exact |
| case_153 | ad_54 | image | 984M Total tokens consumed | exact |
| case_160 | ad_21 | video | Send a free gift secretly | exact |
| case_168 | ad_28 | image | Learn how to get AT&T unlimited starting at $25 mo per line for 4 lines | exact |
| case_170 | ad_110 | image | Easy to set up. Ready to sell. | exact |
| case_170 | ad_107 | video | COUNTLESS | exact |
| case_170 | ad_107 | video | CONSULTING | exact |
| case_172 | ad_75 | image | RENAULT KANGOO VAN | exact |
| case_176 | ad_44 | image | You're glowing | exact |
| case_182 | ad_54 | image | AI costs. Clearer ownership. | exact |
| case_182 | ad_54 | image | See spend by team, project or key where available. | exact |
| case_190 | ad_102 | image | tiramisu base | exact |
| case_190 | ad_101 | image | Matcha tea base | exact |
| case_190 | ad_102 | image | Silky cap | exact |
| case_193 | ad_102 | image | Silky cap & cocoa dusting | exact |
| case_193 | ad_102 | image | layered, creamy, indulgent | exact |
| case_212 | ad_123 | image | Flex a cool hue | exact |
| case_221 | ad_139 | video | New automation | exact |
| case_221 | ad_139 | video | Changelog Draft | exact |
| case_228 | ad_198 | video | This week | exact |
| case_229 | ad_21 | video | Send a free gift secretly | exact |
| case_233 | ad_28 | image | Learn how to get AT&T unlimited starting at $25 mo per line for 4 lines | exact |
| case_236 | ad_13 | video | Pick the time that works for you | exact |
| case_237 | ad_23 | video | Send a free gift secretly to someone special. | exact |
| case_237 | ad_23 | video | Search Cadbury Secret Santa | exact |
| case_241 | ad_211 | image | API Platform Engineering: From API Sprawl to Governed by Default | exact |
| case_241 | ad_211 | image | A faster way to tame API sprawl. | exact |
| case_249 | ad_192 | video | Order ahead in the app | exact |
| case_264 | ad_25 | image | Platform Engineering for Financial Services: From API Sprawl to Governed by Default | exact |
| case_264 | ad_24 | image | Platform engineering tips for a growing API footprint. | exact |
| case_265 | ad_33 | image | A Finer Way To Stack | exact |
| case_268 | ad_202 | video | Summarize key merged PRs this week into a release-note draft. | exact |
| case_283 | ad_44 | image | You're glowing | exact |
| case_285 | ad_123 | image | Flex a cool hue | exact |
| case_300 | ad_110 | image | Easy to set up. Ready to sell. | exact |
| case_303 | ad_33 | image | A Finer Way To Stack | exact |
| case_303 | ad_33 | image | Do More With Stack | exact |
| case_303 | ad_33 | image | Mix. Match. Make It Yours! | exact |
| case_304 | ad_124 | video | COASTAL LIMITED-EDITION COLLECTION | exact |
| case_305 | ad_213 | image | Anchoring furniture keeps homes safer | exact |
| case_313 | ad_81 | video | Low prices, every day. | exact |
| case_315 | ad_117 | video | Being along | spacing differs |
| case_315 | ad_117 | video | distance sister is | exact |
| case_320 | ad_117 | video | Being a long | exact |
| case_328 | ad_117 | video | Being a long | exact |
| case_333 | ad_72 | image | ALL OF AMUL. ALL IN ONE PLACE. | exact |
| case_333 | ad_72 | image | AMUL PARLOUR NOW OPEN AT | exact |
| case_352 | ad_28 | image | Learn how to get AT&T unlimited starting at $25 mo per line for 4 lines | exact |
| case_358 | ad_140 | video | 2 repositories | exact |
| case_359 | ad_122 | image | The Anker | exact |
| case_366 | ad_29 | video | Same phones. New plan. | exact |
| case_371 | ad_75 | image | RENAULT KANGOO VAN | exact |
| case_371 | ad_78 | image | CLOCK IN, FULLY CHARGED | exact |
| case_374 | ad_33 | image | A Finer Way To Stack | exact |
| case_377 | ad_13 | video | Coffee break? We've got you. | exact |
| case_377 | ad_17 | image | trying Dunkin's $6 Meal Deal | exact |
| case_386 | ad_107 | video | Pay with link | exact |
| case_386 | ad_107 | video | Continue with Alipay | exact |
| case_391 | ad_221 | video | Low prices, every day. | exact |
| case_392 | ad_24 | image | Platform engineering tips for a growing API footprint. | exact |
| case_394 | ad_193 | video | Pick the time that works for you | exact |
| case_394 | ad_193 | video | Download the app and join | exact |
| case_407 | ad_51 | video | Red Roof Country Home Gift Set~Secret Attic Playroom~ | exact |
| case_426 | ad_21 | video | Send a free gift secretly | exact |
| case_433 | ad_24 | image | A faster way to tame API sprawl. | exact |
| case_433 | ad_24 | image | Platform engineering tips for a growing API footprint. | exact |
| case_433 | ad_24 | image | Read the guide | exact |
| case_446 | ad_102 | image | tea'ramisu Da Hong Pao Milk tea with Cap | exact |
| case_446 | ad_102 | image | Silky cap & cocoa dusting | exact |
| case_451 | ad_50 | video | Red Roof Cozy Cottage Starter Home / Premier chalet douillet au toit rouge | exact |
| case_452 | ad_72 | image | AMUL PARLOUR NOW OPEN AT | exact |
| case_452 | ad_72 | image | VIDYA NAGAR, NANDKHEDA ROAD, PARBHANI, MAHARASHTRA -431401 | exact |
| case_457 | ad_71 | image | PLOT NO.-29,GUTTA NO-170,MAHAVEER NAGAR CIDCO WALUJ MAHANAGAR ,SAMBHAJINAGAR,MAHARASHTRA-431136 | exact |
| case_482 | ad_102 | image | Da Hong Pao tea | exact |
| case_482 | ad_101 | image | tiramisu base | exact |
| case_482 | ad_101 | image | Matcha tea base | exact |
| case_482 | ad_101 | image | Silky cap | exact |
| case_494 | ad_10 | image | Save $250 | exact |
| case_513 | ad_101 | image | Silky cap | exact |
| case_515 | ad_72 | image | AMUL PARLOUR NOW OPEN AT VIDYA NAGAR, NANDKHEDA ROAD, PARBHANI, MAHARASHTRA -431401 | exact |
| case_521 | ad_75 | image | RENAULT KANGOO VAN | exact |
| case_533 | ad_41 | video | SAMSUNG presents | exact |
| case_533 | ad_41 | video | Switchers | exact |
| case_536 | ad_204 | video | Start selling in minutes with payment links | exact |
| case_571 | ad_21 | video | Send a free gift secretly | exact |
| case_571 | ad_23 | video | Search Cadbury Secret Santa | exact |
| case_577 | ad_51 | video | Red Roof Country Home Gift Set~Secret Attic Playroom~ | exact |
| case_579 | ad_210 | image | Platform Engineering for Financial Services: From API Sprawl to Governed by Default | exact |
| case_579 | ad_210 | image | Platform engineering tips for a growing API footprint. | exact |
| case_592 | ad_75 | image | RENAULT KANGOO VAN | exact |
| case_598 | ad_33 | image | A Finer Way To Stack | exact |
| case_601 | ad_17 | image | trying Dunkin's $6 Meal Deal | exact |
| case_610 | ad_123 | image | Flex a cool hue | exact |
| case_612 | ad_197 | video | AT&T unlimited starting at $25 mo per line for 4 lines | exact |
| case_614 | ad_21 | video | Send a free gift secretly | exact |
| case_614 | ad_21 | video | UK 18+. Ends 20/12/2026 | exact |
| case_627 | ad_203 | video | Release notes draft — August 17–21, 2026 | exact |
| case_627 | ad_202 | video | Put repetitive work on auto-repeat. | exact |
