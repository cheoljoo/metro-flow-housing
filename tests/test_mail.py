import json
import socket
import unittest

from metro import forecast, mail, model

from test_metro import synthetic


class MailTests(unittest.TestCase):
    def summary(self):
        data = synthetic()
        rows, tests, _, _ = forecast.make(data, model.SUBWAY)
        study = {"models": model.SUBWAY.models, "tests": tests, "predictions": rows}
        return json.loads(json.dumps({"origin": data.months[-1], "settled": 0, "economy": [{"name": "금리", "newest": "2021-08-01"}],
                                      "studies": {"a": study, "b": study}}))

    def test_the_mail_tells_what_happened_and_compares_with_the_one_before(self):
        summary = self.summary()
        subject, body, state = mail.build(summary, "error: R-ONE refused\nnot published yet: x\n", False, 12, {}, [("시스템", ["host<1>"])])
        self.assertIn("실패", subject)
        self.assertIn("확인 필요 1줄", subject)
        self.assertTrue(subject.endswith(f" ({socket.gethostname().split('.')[0]})"), subject)
        self.assertIn("host&lt;1&gt;", body)
        for part in ("이번에 한 일", "① 지하철", "② 여러 요인", "코드 변경", "실행 환경"):
            self.assertIn(part, body)
        later = dict(summary, economy=[{"name": "금리", "newest": "2021-09-01"}])
        _, body, _ = mail.build(later, "", True, None, state, [])
        self.assertIn("새 데이터", body)
        self.assertIn("지난 보고", body)

    def test_a_run_without_a_summary_still_gives_a_mail(self):
        subject, body, _ = mail.build(None, "Traceback", False, 1, {}, [])
        self.assertIn("실패", subject)
        self.assertIn("Traceback", body)

    def test_secrets_are_hidden(self):
        self.assertEqual(mail.mask("key abcdef123 end", ["abcdef123", "x"]), "key *** end")


if __name__ == "__main__":
    unittest.main()
