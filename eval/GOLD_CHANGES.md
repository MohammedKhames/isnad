# Gold set changes

Every change to a reviewed question after evaluation, and why.

## g071 — 2026-12-08 (candidates_uae.xlsx, row 3)
- Reason: The question was a fragment of the part-time definition turned into a question; it did not name the term being defined, so the system had to guess which term was meant.
- Old question: ماذا تعني العمل لجهة اتحادية لعدد محدد من الساعات أو الأيام وفقاً لقانون الموارد البشرية الاتحادي في الإمارات؟
- Old expected: يعني العمل من مقر العمل، أو عن بُعد، أو من خلال نمط العمل الهجين بناءً على عقد العمل أو ما يتم الاتفاق عليه بين الجهة الاتحادية والموظف.
- New question: ما تعريف العمل الجزئي وفقاً لقانون الموارد البشرية الاتحادي في الإمارات؟
- New expected: العمل لجهة اتحادية لعدد محدد من الساعات أو الأيام، من مقر العمل أو عن بُعد أو بنمط العمل الهجين، بناءً على عقد العمل أو ما يتم الاتفاق عليه بين الجهة الاتحادية والموظف.

## g032 — earlier, during Step 10 (before this log existed)
- Reason: The LLM-generated expected answer ("Cabinet") was not stated in the source chunk (a hallucination in question generation). The question was kept and converted to a not_in_docs question. This led to adding the evidence check in generate_questions.py and chunk-level retrieval scoring.

## g071 — 2026-12-08 (candidates_uae.xlsx, row 3)
- Reason: Correction of the previous fix: the source chunk (uae_hr_faq_en.pdf p.3) answers 'What does flexible working mean?', not part-time work. The previous fix named the wrong term; the v1 system answer ('flexible work, per the FAQ') was in fact correct.
- Old question: ما تعريف العمل الجزئي وفقاً لقانون الموارد البشرية الاتحادي في الإمارات؟
- Old expected: العمل لجهة اتحادية لعدد محدد من الساعات أو الأيام، من مقر العمل أو عن بُعد أو بنمط العمل الهجين، بناءً على عقد العمل أو ما يتم الاتفاق عليه بين الجهة الاتحادية والموظف.
- New question: ما معنى العمل المرن وفقاً لدليل الأسئلة الشائعة لقانون الموارد البشرية الاتحادي في الإمارات؟
- New expected: العمل لجهة اتحادية لعدد محدد من الساعات أو الأيام، من مقر العمل أو عن بُعد أو بنمط العمل الهجين، بناءً على عقد العمل أو ما يتم الاتفاق عليه بين الجهة الاتحادية والموظف.
