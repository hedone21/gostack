# Rules for changing this plugin

These rules apply when you work on this repository. They are not part of the skills, and plugin users do not load them.

## 1. Keep skill text short

- Say the same thing with fewer words. Do not put text in a skill that the skill does not need to work.
- If you can shorten a skill and keep its behavior, do it. This is always an improvement.
- Polish the sentences you touch.
- After a cut, run `bash tests/check.sh`. If a test pins a sentence you changed, change the test in the same commit.

## 2. Test changes that can change agent behavior

- If a change can change what an agent does, find the likely problems and effects by experiment. Do not close the question by reasoning, and do not skip it.
- Set each test run's cost cap to at least 2x a normal run's cost. In the result table, count the runs that name the budget as their reason to stop.
- A trivial change with almost no effect needs no test.
