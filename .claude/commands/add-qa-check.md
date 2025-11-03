---
description: Add a new quality assurance check to the QA pipeline
tags: [qa, quality, validation, pipeline]
---

Add a new quality assurance check to the 4-stage QA pipeline.

**Steps:**
1. Review the QA pipeline skill at `.claude/skills/quality-assurance-pipeline.md`
2. Identify which stage to add the check:
   - **Stage 1 (Automated QA)**: Add to `app/services/quality_control.py`
   - **Stage 2 (Peer Review)**: Extend peer review criteria
   - **Stage 3 (Expert Review)**: Add expert validation logic
   - **Stage 4 (Consensus)**: Modify voting criteria

3. For Automated QA checks, add to `QualityControlService`:
   ```python
   async def _check_my_new_validation(
       self,
       annotation: Annotation
   ) -> Dict[str, Any]:
       """New validation check"""
       data = annotation.annotation_data
       issues = []

       # Validation logic
       if not self._validate_something(data):
           issues.append("Validation failed")

       score = 1.0 if not issues else 0.0

       return {
           "score": score,
           "details": f"Issues: {issues}" if issues else "Valid",
           "issues": issues
       }
   ```

4. Update `run_automated_qa()` to include new check:
   ```python
   my_check = await self._check_my_new_validation(annotation)
   checks['my_check'] = my_check

   # Update overall score calculation
   overall_score = (
       completeness['score'] * 0.3 +
       format_check['score'] * 0.3 +
       consistency['score'] * 0.2 +
       my_check['score'] * 0.2
   )
   ```

5. Add tests for new validation

**Validation Types:**
- **Completeness**: Required fields present
- **Format**: Schema compliance
- **Consistency**: Internal data consistency
- **Business Rules**: Domain-specific validation
- **Statistical**: Outlier detection
- **Cross-Reference**: Validate against external data
