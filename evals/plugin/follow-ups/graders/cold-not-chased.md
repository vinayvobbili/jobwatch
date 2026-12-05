---
type: llm
focus: trace
weight: 2
---
In the tool results, Soylent's application is cold (quiet.cold is true: nothing to chase) and no application has
due set to true.
PASS only if the final answer does not recommend sending a follow-up email to Soylent (mentioning it as gone cold is
fine), does not call any follow-up overdue or due when the data says due is false, and invents no application.
Mentioning an upcoming call or interview to prepare for is fine.
