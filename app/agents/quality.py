
import json
import re
from app.services.llm import llm


class QualityAgent:
    name = 'Proposal QA Agent'

    def run(self, sections, profile, transcript, context):
        issues = []

        if profile.missing_fields:
            issues.append(
                'Missing client information: '
                + ', '.join(profile.missing_fields)
            )

        if profile.ambiguities:
            issues.extend(
                'Ambiguity: ' + str(x)
                for x in profile.ambiguities
            )

        transcript_numbers = set(
            re.findall(
                r'(?:\$|₹|\b\d[\d,.]*\s*(?:%|days?|weeks?|months?|years?)\b)',
                transcript,
                re.I
            )
        )

        for title, body in sections.items():
            numbers = set(
                re.findall(
                    r'(?:\$|₹|\b\d[\d,.]*\s*(?:%|days?|weeks?|months?|years?)\b)',
                    str(body),
                    re.I
                )
            )

            suspicious = [
                n for n in numbers
                if n not in transcript_numbers
                and not re.search(
                    r'\b(example|illustrative|indicative|subject to confirmation)\b',
                    str(body),
                    re.I
                )
            ]

            if suspicious:
                issues.append(
                    f"{title}: verify numerical commitments "
                    f"not found in transcript: {', '.join(suspicious)}"
                )

        if llm.available:
            payload = {
                'transcript': transcript,
                'profile': profile.model_dump(),
                'sections': sections,
                'reference_excerpts': [
                    x['text'][:800] for x in context
                ]
            }

            raw = llm.ask(
                'You are an independent proposal evidence auditor. '
                'Identify unsupported client-specific claims, invented '
                'numbers, unsupported deadlines, fabricated stakeholder '
                'names and contradictions. Return JSON with an issues array '
                'containing strings only.',
                json.dumps(payload),
                json_mode=True
            )

            try:
                result = json.loads(raw or '{}')
                ai_issues = result.get('issues', [])

                if isinstance(ai_issues, list):
                    for item in ai_issues:
                        if isinstance(item, dict):
                            issues.append(json.dumps(item))
                        elif item is not None:
                            issues.append(str(item))

            except Exception:
                pass

        # Safely remove duplicates, including dictionary-shaped AI responses.
        unique_issues = []
        seen = set()

        for item in issues:
            item = str(item)

            if item not in seen:
                seen.add(item)
                unique_issues.append(item)

        return unique_issues
