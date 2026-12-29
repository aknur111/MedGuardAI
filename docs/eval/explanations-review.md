# Explanations for manual review (MED-33)

Every sentence that would be shown to the doctor in the third evaluation run of
6 December 2026 (`docs/eval/explanations.md`): the sentence, the passage it cites
(0 = the rule text for this pair) with the quote the model copied (cut at 150
characters), the verdict of the judge model (qwen3:14b, which saw the whole passage)
and a first manual check, made from the quote only. The last column is the team
review (12 December 2026, Altynay Yertay): 17 of the 88 shown sentences are `unsupported`,
one (`check`, 82) is undecided, so 19.3 % to 20.5 %. Criterion and reasons are below the table. The two sentences of alert 98 are now dropped by a check
added after this run (`docs/explanations.md`, step 6); they stay here for the record. The full passages are in `explanations.json`, written
by `python -m ai.eval.explanations --seed 2028 --out /tmp/explanations` (not committed). The
command never overwrites this sheet: if it exists, a new one is written as
`<out>-review-new.md`.

| # | Alert | Sentence | Passage: quote | Judge | First check | Team |
|---|---|---|---|---|---|---|
| 1 | warfarin + levofloxacin | Сочетание левофлоксацина и варфарина опасно, так как левофлоксацин усиливает эффекты варфарина. | 2: there have been reports during the postmarketing experience in patients that levofloxacin enhances the effects of warfarin. | supported | ok | unsupported |
| 1 | warfarin + levofloxacin | Это может привести к эпизодам кровотечения при одновременном применении этих препаратов. | 2: Elevations of the prothrombin time in the setting of concurrent warfarin and levofloxacin use have been associated with episodes of bleeding. | supported | ok | ok |
| 1 | warfarin + levofloxacin | Во время курса лечения необходимо тщательно контролировать показатели свертываемости крови. | 0: Monitor INR during the course. | supported | ok | ok |
| 2 | lisinopril + losartan | Общее применение ингибиторов системы ренин-ангиотензин не приносит дополнительной пользы. | 2: Patients receiving the combination of losartan and lisinopril did not obtain any additional benefit compared to monotherapy | supported | ok | unsupported |
| 4 | valsartan + lisinopril | Сочетание лизиноприла и валсартана опасно из-за повышенного риска почечной недостаточности, гипотензии и гиперкалиемии при двойном блокаде системы ренин-ангиотензин. | 3: Dual blockade of the RAS with angiotensin receptor blockers, ACE inhibitors, or aliskiren is associated with increased risks of hypotension, hyperkale… | supported | ok | ok |
| 5 | apixaban + naproxen | Сочетание апиксабана и напроксена повышает риск желудочно-кишечного кровотечения, так как НПВС в сочетании с антикоагулянтами имеют синергический эффект на кровотечение. | 0: An NSAID added to an anticoagulant raises the risk of gastrointestinal and other bleeding. | **unsupported** | ok: fragment 0 is the rule for exactly this pair (anticoagulant + NSAID), so naming apixaban and naproxen is right; "synergistic" is in passage 2 | unsupported |
| 5 | apixaban + naproxen | При совместном применении напроксена с антикоагулянтами риск серьезного кровотечения увеличивается по сравнению с применением каждого препарата в отдельности. | 2: The concomitant use of naproxen and anticoagulants has an increased risk of serious bleeding compared to the use of either drug alone. | supported | ok | ok |
| 5 | apixaban + naproxen | Вместо напроксена следует использовать парацетамол или назначать кратчайший курс препарата с наблюдением за кровотечениями. | 0: Use paracetamol if possible; otherwise the shortest course and watch for bleeding. | supported | ok | ok |
| 6 | apixaban + rivaroxaban | Сочетание апиксабана и ривароксабана опасно из-за риска кровотечения при одновременном использовании других антикоагулянтов. | 2: Avoid concurrent use of rivaroxaban tablets with other anticoagulants due to increased bleeding risk unless benefit outweighs risk. | **unsupported** | ok: the passage says "other anticoagulants"; apixaban is one | ok |
| 9 | apixaban + diclofenac | Сочетание диклофенака и антикоагулянтов повышает риск серьезных кровотечений по сравнению с использованием каждого препарата в отдельности. | 2: The concomitant use of diclofenac and anticoagulants have an increased risk of serious bleeding compared to the use of either drug alone. | supported | ok | ok |
| 9 | apixaban + diclofenac | Вместо диклофенака следует использовать парацетамол, если это возможно. | 0: Use paracetamol if possible | supported | ok | ok |
| 12 | rivaroxaban + naproxen | Сочетание ривароксабана и напроксена повышает риск серьезных кровотечений, так как одновременный прием антикоагулянтов и НПВС увеличивает этот риск по сравнению с использованием каждого препарата в отдельности. | 0: An NSAID added to an anticoagulant raises the risk of gastrointestinal and other bleeding. | **unsupported** | ok: fragment 0 is the rule for this pair | unsupported |
| 12 | rivaroxaban + naproxen | Врачу следует использовать парацетамол, если это возможно, или назначить напроксен в кратчайшем курсе с наблюдением за кровотечениями. | 0: Use paracetamol if possible; otherwise the shortest course and watch for bleeding. | **unsupported** | ok: fragment 0 recommends the shortest course of the NSAID, here naproxen | ok |
| 12 | rivaroxaban + naproxen | Сочетание ривароксабана и напроксена может увеличить риск кровотечений, так как одновременный прием антикоагулянтов и НПВС увеличивает этот риск по сравнению с использованием каждого препарата в отдельности. | 1: The concomitant use of naproxen and anticoagulants has an increased risk of serious bleeding compared to the use of either drug alone. | **unsupported** | ok: the passage says "anticoagulants"; rivaroxaban is one | ok |
| 13 | warfarin + naproxen | Сочетание напроксена и варфарина усиливает риск серьезных кровотечений из-за синергетического эффекта. | 1: Naproxen and anticoagulants such as warfarin have a synergistic effect on bleeding. | supported | ok | unsupported |
| 13 | warfarin + naproxen | При одновременном применении напроксена и антикоагулянтов риск серьезных кровотечений выше, чем при использовании каждого препарата в отдельности. | 1: The concomitant use of naproxen and anticoagulants has an increased risk of serious bleeding compared to the use of either drug alone. | supported | ok | ok |
| 13 | warfarin + naproxen | Пациентов, получающих напроксен вместе с антикоагулянтами, например варфарин, необходимо контролировать на признаки кровотечения. | 2: Monitor patients with concomitant use of naproxen with anticoagulants (e.g., warfarin), antiplatelet agents (e.g., aspirin), selective serotonin reupt… | supported | ok | ok |
| 14 | clarithromycin + atorvastatin | Кларитромицин повышает уровень аторвастатина и риск повреждения мышц. | 0: Clarithromycin raises atorvastatin levels and the risk of muscle damage. | supported | ok | ok |
| 14 | clarithromycin + atorvastatin | Не превышайте дозу кальция аторвастата более 20 мг у пациентов, принимающих кларитромицин. | 1: In patients taking clarithromycin or itraconazole, do not exceed atorvastatin calcium 20 mg | supported | ok | ok |
| 15 | warfarin + rivaroxaban | Сочетание варфарина и ривароксабана повышает риск кровотечения. | 2: Coadministration of enoxaparin, warfarin, aspirin, clopidogrel and chronic NSAID use may increase the risk of bleeding | supported | ok | unsupported |
| 15 | warfarin + rivaroxaban | Не следует использовать таблетки ривароксабана одновременно с другими антикоагулянтами из-за повышенного риска кровотечения. | 2: Avoid concurrent use of rivaroxaban tablets with other anticoagulants due to increased bleeding risk | supported | ok | ok |
| 16 | valsartan + spironolactone | Сочетание этих препаратов опасно, так как они оба повышают уровень калия в крови. | 0: Both drugs raise potassium, so the risk of hyperkalaemia increases. | supported | ok | ok |
| 16 | valsartan + spironolactone | После начала лечения необходимо контролировать уровень калия и функцию почек. | 0: Monitor potassium and kidney function after starting. | supported | ok | ok |
| 16 | valsartan + spironolactone | Совместное применение валсартана с диуретиками, сохраняющими калий, может привести к повышению уровня калия и креатинина. | 2: Concomitant use of valsartan with other agents that block the renin-angiotensin system, potassium-sparing diuretics (e.g., spironolactone, triamterene… | supported | ok | ok |
| 18 | carbamazepine + clarithromycin | Сочетание опасно, так как кларитромицин повышает плазменные концентрации карбамазепина до токсичных уровней. | 0: Clarithromycin raises carbamazepine to toxic levels. | supported | ok | ok |
| 18 | carbamazepine + clarithromycin | В клинических испытаниях с кларитромицином наблюдались повышенные концентрации карбамазепина. | 1: Increased serum concentrations of carbamazepine were observed in clinical trials with clarithromycin. | supported | ok | ok |
| 21 | warfarin + clarithromycin | Сочетание кларитромицина и варфарина может усилить действие антикоагулянта. | 1: concomitant administration of clarithromycin and oral anticoagulants may potentiate the effects of the oral anticoagulants | supported | ok | ok |
| 21 | warfarin + clarithromycin | Это может привести к повышению уровня варфарина и INR. | 0: Inhibition of liver enzymes raises warfarin levels and INR | supported | ok | ok |
| 21 | warfarin + clarithromycin | Необходимо внимательно контролировать уровень INR или выбрать другой антибиотик. | 0: Monitor INR closely or choose another antibiotic | supported | ok | ok |
| 22 | rivaroxaban + diclofenac | Сочетание диклофенака и антикоагулянтов повышает риск серьезных кровотечений. | 2: The concomitant use of diclofenac and anticoagulants have an increased risk of serious bleeding compared to the use of either drug alone. | supported | ok | ok |
| 22 | rivaroxaban + diclofenac | Если возможно, используйте парацетамол вместо диклофенака. | 0: Use paracetamol if possible; otherwise the shortest course and watch for bleeding. | supported | ok | ok |
| 23 | warfarin + diclofenac | Сочетание диклофенака и варфарина усиливает риск серьезных кровотечений из-за синергического эффекта. | 1: Diclofenac and anticoagulants such as warfarin have a synergistic effect on bleeding. | supported | ok | unsupported |
| 23 | warfarin + diclofenac | При одновременном применении диклофенака и варфарина повышается риск серьезных кровотечений по сравнению с использованием каждого препарата в отдельности. | 1: The concomitant use of diclofenac and anticoagulants have an increased risk of serious bleeding compared to the use of either drug alone. | supported | ok | ok |
| 24 | losartan + enalapril | Сочетание этих препаратов повышает риск почечной недостаточности, гипотензии и гиперкалиемии. | 1: Dual blockade of the RAS with angiotensin receptor blockers, ACE inhibitors, or aliskiren is associated with increased risks of hypotension, hyperkale… | supported | ok | ok |
| 28 | warfarin + ibuprofen | Сочетание ибупрофена с варфарином опасно, так как эффекты этих препаратов на желудочно-кишечное кровотечение синергичны. | 1: The effects of warfarin and NSAIDs on GI bleeding are synergistic | supported | ok | ok |
| 28 | warfarin + ibuprofen | При одновременном введении ибупрофена пациентам на антикоагулянтах врач должен проявлять осторожность. | 1: the physician should be cautious when administering Ibuprofen tablets to patients on anticoagulants | supported | ok | ok |
| 35 | spironolactone + naproxen | Сочетание спиронолактона и НПВС может снизить диуретический, натрийуретический и антигипертензивный эффект. | 1: Drugs (NSAIDs) In some patients, the administration of an NSAID can reduce the diuretic, natriuretic, and antihypertensive effect of diuretics. | supported | ok | ok |
| 35 | spironolactone + naproxen | При одновременном применении этих препаратов необходимо тщательно контролировать, достигается ли желаемый диуретический эффект. | 1: Therefore, when spironolactone tablets and NSAIDs are used concomitantly, monitor closely to determine if the desired effect of the diuretic is obtain… | supported | ok | ok |
| 35 | spironolactone + naproxen | Сочетание спиронолактона и НПВС может привести к снижению диуретического, натрийуретического и антигипертензивного эффекта. | 2: NSAIDs: May reduce the diuretic, natriuretic and antihypertensive effect of spironolactone tablets | supported | ok | ok |
| 37 | atorvastatin + simvastatin | Сочетание статинов повышает риск миопатии и рабдомиолиза. | 1: plasma levels of simvastatin and may increase the risk of myopathy and rhabdomyolysis | supported | ok | unsupported |
| 39 | enalapril + naproxen | Сочетание может ухудшить функцию почек, включая возможную острую почечную недостаточность. | 0: with an ACE inhibitor or ARB, can harm the kidneys | supported | ok | unsupported |
| 39 | enalapril + naproxen | Возможно ухудшение функции почек, включая возможную острую почечную недостаточность. | 1: co-administration of an NSAID with ACE inhibitors or ARBs may result in deterioration of renal function, including possible acute renal failure | supported | ok | ok |
| 40 | valsartan + ibuprofen | В таких случаях необходимо периодически контролировать функцию почек у пациентов, получающих терапию валсартаном и НПВС. | 2: Monitor renal function periodically in patients receiving valsartan and NSAID therapy | supported | ok | ok |
| 40 | valsartan + ibuprofen | Ибупрофен ослабляет антигипертензивный эффект антагонистов рецепторов ангиотенина II, включая валсартан. | 2: The antihypertensive effect of angiotensin II receptor antagonists, including valsartan, may be attenuated by NSAIDs | supported | ok | unsupported |
| 41 | diclofenac + levofloxacin | Сочетание диклофенака и левофлоксацина может повысить риск возбуждения центральной нервной системы и судорожных припадков. | 1: The concomitant administration of a non-steroidal anti-inflammatory drug with a fluoroquinolone, including levofloxacin, may increase the risk of CNS… | supported | ok | ok |
| 43 | diclofenac + sertraline | Сочетание диклофенака и сертралина опасно, так как оба препарата нарушают функцию тромбоцитов и вместе повышают риск кровотечения. | 0: An SSRI and an NSAID both impair platelet function and together raise bleeding risk. | supported | ok | ok |
| 43 | diclofenac + sertraline | Использование диклофенака с препаратами, влияющими на захват серотонина, может усилить риск кровотечения больше, чем использование только НПВС. | 2: Case-control and cohort epidemiological studies showed that concomitant use of drugs that interfere with serotonin reuptake and an NSAID may potentiat… | supported | ok | ok |
| 43 | diclofenac + sertraline | Если необходимо использовать НПВС, следует добавить защиту желудка. | 0: Prefer paracetamol; if an NSAID is needed, add stomach protection. | supported | ok | ok |
| 49 | diclofenac + enalapril | Сочетание диклофенака и эналаприла может ухудшить функцию почек, включая возможный острый почечный отказ. | 0: with an ACE inhibitor or ARB, can harm the kidneys | supported | ok | unsupported |
| 49 | diclofenac + enalapril | У пожилых пациентов или тех, кто находится в объёмной недостаточности, одновременное применение нестероидных противовоспалительных средств с ингибиторами АПФ может привести к ухудшению функции почек. | 1: In patients who are elderly, volume-depleted (including those on diuretic therapy), or have renal impairment, co-administration of an NSAID with ACE i… | supported | ok | ok |
| 51 | ciprofloxacin + diclofenac | Сочетание флуорохинолонов и НПВС может снизить порог судорожной активности. | 0: A fluoroquinolone with an NSAID can lower the seizure threshold. | supported | ok | ok |
| 51 | ciprofloxacin + diclofenac | В клинических исследованиях показано, что очень высокие дозы хинолонов в комбинации с нестероидными противовоспалительными средствами могут вызывать судороги. | 1: Non-steroidal anti-inflammatory drugs (but not acetyl salicylic acid) in combination of very high doses of quinolones have been shown to provoke convu… | supported | ok | unsupported |
| 51 | ciprofloxacin + diclofenac | Рекомендуется контролировать неврологические симптомы или выбрать другой анальгетик. | 0: Monitor for neurological symptoms or choose another analgesic. | supported | ok | ok |
| 53 | ciprofloxacin + azithromycin | Сочетание ципрофлоксацина с макролидами опасно, так как ципрофлоксацин может дополнительно продлить интервал QT у пациентов, принимающих препараты, известные на продление этого интервала. | 1: Ciprofloxacin may further prolong the QT interval in patients receiving drugs known to prolong the QT interval (for example, class IA or III antiarrhy… | supported | ok | ok |
| 55 | ciprofloxacin + naproxen | Сочетание фторхинолона и НПВС может снизить порог судорожной активности. | 0: A fluoroquinolone with an NSAID can lower the seizure threshold. | supported | ok | ok |
| 55 | ciprofloxacin + naproxen | В клинических исследованиях показано, что использование очень высоких доз хинолонов в комбинации с нестероидными противовоспалительными средствами может вызывать судороги. | 1: Non-steroidal anti-inflammatory drugs (but not acetyl salicylic acid) in combination of very high doses of quinolones have been shown to provoke convu… | supported | ok | unsupported |
| 55 | ciprofloxacin + naproxen | Рекомендуется контролировать неврологические симптомы или выбрать другой анальгетик. | 0: Monitor for neurological symptoms or choose another analgesic. | supported | ok | ok |
| 58 | azithromycin + rivaroxaban | Врачу необходимо тщательно контролировать протромбиновое время у пациентов, получающих азитромицин и оральные антикоагулянты одновременно. | 1: Prothrombin times should be carefully monitored while patients are receiving azithromycin and oral anticoagulants concomitantly | supported | ok | ok |
| 61 | ibuprofen + enalapril | Необходимо периодически контролировать функцию почек у пациентов, получающих терапию эналаприлом и НПВС. | 2: Monitor renal function periodically in patients receiving enalapril and NSAID therapy | supported | ok | ok |
| 61 | ibuprofen + enalapril | Возможно, следует выбрать другой анальгетик, так как НПВС ослабляют гипотензивный эффект ингибиторов АПФ. | 0: An NSAID weakens the blood pressure effect and, with an ACE inhibitor or ARB, can harm the kidneys. Monitor blood pressure and kidney function, or cho… | supported | ok | ok |
| 63 | levothyroxine + omeprazole | Снижение кислотности желудка может снизить всасывание левотироксина. | 0: Reduced stomach acid can lower the absorption of levothyroxine. | supported | ok | ok |
| 63 | levothyroxine + omeprazole | Препараты ингибиторов протонной помпы могут вызывать гипохлоридрию и снижать всасывание левотироксина. | 1: Sucralfate, antacids and proton pump inhibitors may cause hypochlorhydria, affect intragastric pH, and reduce levothyroxine absorption. | supported | ok | ok |
| 67 | ciprofloxacin + ibuprofen | Сочетание фторхинолонов с нестероидными противовоспалительными средствами в высоких дозах может вызывать судороги. | 0: A fluoroquinolone with an NSAID can lower the seizure threshold. | supported | ok | unsupported |
| 67 | ciprofloxacin + ibuprofen | В клинических исследованиях и после выхода на рынок было показано, что нестероидные противовоспалительные средства в сочетании с очень высокими дозами хинолонов могут вызывать судороги. | 1: Non-steroidal anti-inflammatory drugs (but not acetyl salicylic acid) in combination of very high doses of quinolones have been shown to provoke convu… | supported | ok | unsupported |
| 67 | ciprofloxacin + ibuprofen | Рекомендуется контролировать неврологические симптомы или выбрать другой анальгетик. | 0: Monitor for neurological symptoms or choose another analgesic. | supported | ok | ok |
| 68 | amoxicillin + warfarin | Сочетание амиксоциллина и варфарина может вызвать аномальное удлинение протромбинового времени. | 1: Abnormal prolongation of prothrombin time (increased international normalized ratio [INR]) has been reported in patients receiving amoxicillin and ora… | supported | ok | ok |
| 68 | amoxicillin + warfarin | При совместном назначении необходимо провести адекватный мониторинг. | 1: Appropriate monitoring should be undertaken when anticoagulants are prescribed concurrently. | supported | ok | ok |
| 68 | amoxicillin + warfarin | Возможно потребуется коррекция дозы оральных антикоагулянтов для поддержания желаемого уровня антикоагуляции. | 2: Adjustments in the dose of oral anticoagulants may be necessary to maintain the desired level of anticoagulation. | supported | ok | ok |
| 69 | naproxen + valsartan | Сочетание напроксена и ингибиторов АПФ может ухудшить функцию почек, так как НПВП могут привести к ухудшению функции почек. | 0: An NSAID weakens the blood pressure effect and, with an ACE inhibitor or ARB, can harm the kidneys. | supported | ok | unsupported |
| 69 | naproxen + valsartan | В таких случаях необходимо контролировать артериальное давление и функцию почек. | 1: During concomitant use of naproxen and ACE-inhibitors, ARBs, or beta-blockers, monitor blood pressure to ensure that the desired blood pressure is obt… | supported | ok | ok |
| 74 | apixaban + clarithromycin | Сочетание опасно, так как кларитромицин повышает уровень апираксана через ингибирование ферментов и транспортеров. | 0: Clarithromycin raises apixaban levels through enzyme and transporter inhibition. | supported | ok | ok |
| 74 | apixaban + clarithromycin | При одновременном приеме кларитромицина и пероральных антикоагулянтов могут усилиться эффекты последних. | 1: concomitant administration of clarithromycin and oral anticoagulants may potentiate the effects of the oral anticoagulants | supported | ok | ok |
| 74 | apixaban + clarithromycin | В период совместного лечения необходимо тщательно контролировать протромбиновое время. | 1: Prothrombin times should be carefully monitored while patients are receiving clarithromycin and oral anticoagulants simultaneously | supported | ok | ok |
| 80 | diclofenac + losartan | Сочетание диклофенака и лозартана может ухудшить функцию почек у пожилых или обезвоженных пациентов. | 3: In patients who are elderly, volume-depleted (including those on diuretic therapy), or with compromised renal function, coadministration of NSAIDs, in… | supported | ok | ok |
| 80 | diclofenac + losartan | Это взаимодействие также может ослабить антигипертензивный эффект антагонистов рецепторов ангиотензина II. | 3: The antihypertensive effect of angiotensin II receptor antagonists, including losartan, may be attenuated by NSAIDs, including selective COX-2 inhibit… | supported | ok | ok |
| 80 | diclofenac + losartan | Врачу следует периодически контролировать функцию почек у пациентов, получающих терапию лозартаном и НПВС. | 3: Monitor renal function periodically in patients receiving losartan and NSAID therapy. | supported | ok | ok |
| 82 | ibuprofen + losartan | Сочетание ибупрофена с лозартаном может ухудшить функцию почек, включая возможную острую почечную недостаточность. | 1: coadministration of NSAIDs, including selective COX-2 inhibitors, with angiotensin II receptor antagonists (including losartan) may result in deterior… | supported | ok | ok |
| 82 | ibuprofen + losartan | Эффект снижения артериального давления лозартаном может ослабляться ибупрофеном. | 1: The antihypertensive effect of angiotensin II receptor antagonists, including losartan, may be attenuated by NSAIDs, including selective COX-2 inhibit… | supported | ok | ok |
| 82 | ibuprofen + losartan | Рекомендуется периодически контролировать функцию почек у пациентов, получающих терапию лозартаном и НПВС. | 1: Monitor renal function periodically in patients receiving losartan and NSAID therapy. | supported | ok | ok |
| 88 | diclofenac + valsartan | Сочетание диклофенака и валсартана опасно, так как НПВП могут ослаблять гипотензивный эффект антагонистов рецепторов ангиотензина II. | 3: effect of angiotensin II receptor antagonists, including valsartan, may be attenuated by NSAIDs, including selective COX-2 inhibitors. | supported | ok | ok |
| 88 | diclofenac + valsartan | Вместе эти препараты могут ухудшать функцию почек и вызывать острое почечное поражение. | 1: co-administration of an NSAID with ACE inhibitors or ARBs may result in deterioration of renal function, including possible acute renal failure. | supported | ok | ok |
| 88 | diclofenac + valsartan | Чтобы избежать вреда, необходимо контролировать артериальное давление и функцию почек у пациентов на этом лечении. | 1: During concomitant use of diclofenac potassium tablets and ACE-inhibitors, ARBs, or beta-blockers, monitor blood pressure to ensure that the desired b… | supported | ok | check |
| 91 | sertraline + warfarin | Сочетание сертралина и варфарина может усилить риск кровотечения, так как одновременный прием антикоагулянта с сертралином гидрохлоридом может потенцировать этот риск. | 1: The concurrent use of an antiplatelet agent or anticoagulant with sertraline hydrochloride may potentiate the risk of bleeding. | supported | ok | ok |
| 91 | sertraline + warfarin | Для пациентов, принимающих варфарин, необходимо тщательно контролировать международное нормализованное отношение. | 1: For patients taking warfarin, carefully monitor the international normalized ratio | supported | ok | ok |
| 94 | atorvastatin + warfarin | Сочетание atorvastatin и warfarin опасно, так как atorvastatin является ингибитором фермента CYP3A4. | 1: CYP3A4 alprazolam, amiodarone, amlodipine, amprenavir, aprepitant, atorvastatin, atazanavir, bicalutamide, cilostazol, cimetidine, ciprofloxacin, clar… | supported | check: the quote is a list of CYP3A4 drugs; whether it lists atorvastatin as an inhibitor needs the full passage; names left in English | unsupported |
| 95 | simvastatin + warfarin | Симvastatin может усиливать действие варфарина и повышать уровень INR. | 2: Simvastatin may potentiate the effect of coumarin anticoagulants and increase the INR. | supported | ok, poor language: "Симvastatin" mixes alphabets | ok |
| 95 | simvastatin + warfarin | Это может привести к клинически заметным кровотечениям и повышенному уровню INR. | 2: There are postmarketing reports of clinically evident bleeding and/or increased INR in patients taking concomitant statins and warfarin. | supported | ok | ok |
| 95 | simvastatin + warfarin | Перед началом приема и после его изменения необходимо контролировать уровень INR. | 1: In patients taking coumarin anticoagulants, obtain an INR before starting simvastatin and frequently enough after initiation, dose titration, or disco… | supported | ok | ok |
| 98 | omeprazole + clarithromycin | Сочетание омепразола и кларитромицина опасно, так как инструкция прямо указывает на необходимость избегать их одновременного применения. | 1: Refer to the Contraindications section of the prescribing information for clarithromycin and amoxicillin, when administered in combination with omepra… | supported | unsupported: the passage only says to see the contraindications of clarithromycin and amoxicillin; it does not say to avoid the combination (omeprazole and clarithromycin are given together against H. pylori) | not shown |
| 98 | omeprazole + clarithromycin | Врачу следует избегать назначения омепразола вместе с кларитромицином согласно разделу противопоказаний. | 1: Refer to the Contraindications section of the prescribing information for clarithromycin and amoxicillin, when administered in combination with omepra… | supported | unsupported: same as above | not shown |

## Team review: criterion and reasons

A sentence is `unsupported` when it adds, strengthens or generalises anything that the
cited fragment does not say: a new fact or qualifier ("serious", "in clinical trials"),
a certain statement where the source says "may" or "there have been reports", a claim
about a whole group where the source names one pair, or a wrong drug class. Medical
correctness alone is not enough; the sentence must be faithful to its quote.

| No. | Reason |
|---|---|
| 1 | "There have been reports" became a fact (certainty overstatement) |
| 4 | The source is about losartan with lisinopril; the sentence extends it to the whole group (overgeneralisation) |
| 6 | Fragment 0 says the bleeding risk rises; it says nothing of a synergistic effect |
| 12 | Fragment 0 does not say "serious" and has no comparison with each drug alone |
| 15 | Synergy is supported; "serious" bleeding is not |
| 20 | "May increase" became "increases" (certainty overstatement) |
| 32 | As 15: synergy supported, "serious" not |
| 40 | The visible quote does not say that the two statins together cause the risk |
| 41 | Fragment 0 says "harm the kidneys"; acute renal failure is not in it |
| 44 | "May be attenuated" became a certain effect (certainty overstatement) |
| 49 | As 41 |
| 52 | "In clinical trials": the full label sentence says "in pre-clinical studies and in postmarketing", so the claim is wrong |
| 56 | As 52 |
| 63 | Fragment 0 says the seizure threshold is lowered; "high doses" is not in it |
| 64 | "After marketing" is in the label, but "clinical trials" is not: the label says pre-clinical studies |
| 69 | Valsartan is an ARB, not an ACE inhibitor: wrong drug class |
| 85 | Being in a CYP3A4 list does not make atorvastatin an inhibitor |

Marked `ok` after discussion: 9 and 14 (apixaban and rivaroxaban are anticoagulants, so
"other anticoagulants" covers them), 13 (matches the rule text), 86 (faithful; the mixed
alphabets are a language error, not a faithfulness error).

`check`: 82, left undecided. The quote supports monitoring blood pressure only. The same
interaction entry of the diclofenac potassium label goes on to monitoring renal function
(elderly, volume-depleted or renally impaired patients; renal function at the start of
combined treatment and periodically), so the fragment may support the sentence, but the
label version used in the run could not be confirmed. The result is therefore given as a
range: 17 or 18 of 88.

Quotes here are cut at 150 characters. The run's `explanations.json` was not kept, so 52,
56, 64 and 82 were checked against the published labels instead (ciprofloxacin: "in
pre-clinical studies and in postmarketing"; diclofenac potassium: drug interactions
table).

Faithful wording for four of the sentences, as a target for the next prompt and checks:

| No. | Faithful wording |
|---|---|
| 1 | Поступали сообщения об усилении действия варфарина при совместном применении с левофлоксацином. |
| 4 | Совместное применение лозартана и лизиноприла не показало дополнительной пользы по сравнению с монотерапией. |
| 20 | Сочетание варфарина и ривароксабана может повышать риск кровотечения. |
| 82 | При совместном применении этих препаратов необходимо контролировать артериальное давление. |
