"""J9 F1: intentional test failure.

Exists only on the temporary branch j9/f1-test-failure and must never be
merged. It proves that a failing test stops the Jenkins pipeline at the
Test stage, so Build image, Smoke test and Publish never run.
"""


def test_j9_intentional_failure():
    assert False, "J9 F1: intentional test failure"
