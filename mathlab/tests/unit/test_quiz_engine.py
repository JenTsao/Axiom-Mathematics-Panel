"""测验引擎回归测试。

覆盖题目归一化、四种题型的确定性判分边界、AI 判分解析、学生画像回写，
以及 ``generate_math_quiz`` 工具 schema 的扩展校验。
"""

import pytest
from PySide6.QtCore import Qt

from mathlab.core.ai_tools import validate_tool_call
from mathlab.core.quiz_engine import (
    QuizEngine,
    normalize_question,
    normalize_quiz,
    validate_question,
)
from mathlab.core.student_model import StudentModel


def _question(question_type, answer, options=None, **extra):
    return normalize_question(
        {"type": question_type, "question": "1+1=?", "answer": answer, "options": options or [], **extra}
    )


class TestNormalizeQuestion:
    @pytest.mark.unit
    def test_legacy_tool_names_are_mapped(self):
        question = normalize_question(
            {
                "question_type": "multiple_choice",
                "question_text": "勾股定理中 c 等于？",
                "correct_answer": "B",
                "knowledge_point": "勾股定理",
                "options": ["a+b", "sqrt(a^2+b^2)"],
            }
        )

        assert question["type"] == "single"
        assert question["question"] == "勾股定理中 c 等于？"
        assert question["answer"] == "B"
        assert question["id"] == "q1"

    @pytest.mark.unit
    def test_invalid_items_are_dropped(self):
        quiz = normalize_quiz(
            [
                {"type": "single", "question": "ok", "answer": "A", "options": ["a", "b"]},
                {"type": "hologram", "question": "bad type"},
                {"type": "single", "answer": "A"},
                "junk",
            ]
        )

        assert [q["question"] for q in quiz["questions"]] == ["ok"]

    @pytest.mark.unit
    def test_single_question_dict_and_questions_container(self):
        single = normalize_quiz({"type": "fill_blank", "question": "1+1", "answer": "2"})
        container = normalize_quiz({"questions": [{"type": "fill_blank", "question": "2+2", "answer": "4"}]})

        assert len(single["questions"]) == 1 and len(container["questions"]) == 1
        assert normalize_quiz(None) == {"questions": []}

    @pytest.mark.unit
    def test_validate_question_reports_errors(self):
        assert validate_question(_question("single", "C", ["a", "b"])) == ["标准答案无法对应到选项"]
        assert validate_question(_question("single", "A", ["a"])) == ["选择题需要 2 到 8 个选项，当前 1 个"]
        assert validate_question(_question("fill_blank", "")) == ["缺少标准答案"]
        assert validate_question(_question("multiple", ["A", "B"], ["a", "b", "c"])) == []
        assert validate_question(_question("single", ["A", "B"], ["a", "b"])) == ["单选题的标准答案只能有一个选项"]


class TestChoiceGrading:
    @pytest.mark.unit
    def test_single_accepts_letter_case_text_and_index(self):
        question = _question("single", "B", ["1", "2", "3"])
        engine = QuizEngine()

        assert engine.grade(question, "B")["correct"] is True
        assert engine.grade(question, "b")["correct"] is True
        assert engine.grade(question, "2")["correct"] is True
        assert engine.grade(question, 1)["correct"] is True
        assert engine.grade(question, "B. 2")["correct"] is True

    @pytest.mark.unit
    def test_single_wrong_and_unrecognized(self):
        question = _question("single", "B", ["1", "2", "3"], explanation="因为 1+1=2")
        engine = QuizEngine()

        wrong = engine.grade(question, "A")
        assert wrong["correct"] is False and wrong["score"] == 0.0 and wrong["hint"] == "因为 1+1=2"
        unrecognized = engine.grade(question, "Z")
        assert unrecognized["correct"] is False
        assert "2" in unrecognized["hint"]

    @pytest.mark.unit
    def test_multiple_ignores_order_and_accepts_several_spellings(self):
        question = _question("multiple", ["A", "C"], ["甲", "乙", "丙"])
        engine = QuizEngine()

        assert engine.grade(question, ["C", "A"])["correct"] is True
        assert engine.grade(question, "A,C")["correct"] is True
        assert engine.grade(question, "CA")["correct"] is True
        assert engine.grade(question, "甲；丙")["correct"] is True

    @pytest.mark.unit
    def test_multiple_partial_wrong_and_unrecognized(self):
        question = _question("multiple", ["A", "C"], ["甲", "乙", "丙"])
        engine = QuizEngine()

        partial = engine.grade(question, ["A"])
        assert partial["correct"] is False and partial["partial"] is True and partial["score"] == 0.5
        assert engine.grade(question, ["A", "B", "C"])["partial"] is False
        assert engine.grade(question, ["A", "Z"])["correct"] is False


class TestFillBlankGrading:
    @pytest.mark.unit
    def test_text_normalization(self):
        engine = QuizEngine()

        assert engine.grade(_question("fill_blank", "Yes"), "  YES ")["correct"] is True
        assert engine.grade(_question("fill_blank", "１２"), "12")["correct"] is True
        assert engine.grade(_question("fill_blank", "等腰三角形"), " 等腰 三角形 ")["correct"] is True
        assert engine.grade(_question("fill_blank", "x + 1"), "x+1")["correct"] is True

    @pytest.mark.unit
    def test_numeric_tolerance(self):
        engine = QuizEngine(tolerance=1e-3)

        assert engine.grade(_question("fill_blank", "1/3"), "0.3333")["correct"] is True
        assert engine.grade(_question("fill_blank", "0.5"), "50%")["correct"] is False
        assert QuizEngine(tolerance=1e-9).grade(_question("fill_blank", "1/3"), "0.3333")["correct"] is False

    @pytest.mark.unit
    def test_formula_equivalence(self):
        engine = QuizEngine()

        assert engine.grade(_question("fill_blank", "(x+1)^2"), "x^2 + 2x + 1")["correct"] is True
        assert engine.grade(_question("fill_blank", "(x+1)^2"), "x^2 + 2x + 2")["correct"] is False

    @pytest.mark.unit
    def test_unsafe_expression_is_not_executed(self):
        result = QuizEngine().grade(_question("fill_blank", "1"), "__import__('os').getpid()")

        assert result["correct"] is False

    @pytest.mark.unit
    def test_alternative_answers(self):
        question = _question("fill_blank", ["1/2", "0.5"])

        assert QuizEngine().grade(question, "0.5")["correct"] is True


class TestAiGrading:
    class _Manager:
        def __init__(self, reply):
            self.client = object()
            self.reply = reply
            self.calls = []

        def complete(self, messages, temperature=0.3, slot=None):
            self.calls.append({"messages": messages, "temperature": temperature, "slot": slot})
            return self.reply

    @pytest.mark.unit
    def test_short_answer_needs_ai(self):
        result = QuizEngine().grade(_question("short_answer", "因为内错角相等"), "内错角相等")

        assert result["correct"] is None and result["method"] == "needs_ai"

    @pytest.mark.unit
    def test_ai_verdicts(self):
        question = _question("short_answer", "参考答案", knowledge_point="平行线")
        for reply, expected in (
            ('```json\n{"verdict": "correct", "reason": "等价", "hint": ""}\n```', (True, False, 1.0)),
            ('{"verdict": "partial", "reason": "缺一步", "hint": "想想内错角"}', (False, True, 0.5)),
            ('{"verdict": "wrong", "reason": "混淆了同位角", "hint": "画个图"}', (False, False, 0.0)),
        ):
            manager = self._Manager(reply)
            result = QuizEngine(ai_manager=manager).grade_with_ai(question, "学生作答")

            assert (result["correct"], result["partial"], result["score"]) == expected
            assert result["method"] == "ai"
            assert manager.calls[0]["slot"] == "grading"
            assert manager.calls[0]["temperature"] == 0.0

    @pytest.mark.unit
    def test_unparseable_or_missing_ai(self):
        question = _question("short_answer", "参考答案")

        garbage = QuizEngine(ai_manager=self._Manager("我觉得差不多")).grade_with_ai(question, "答案")
        assert garbage["correct"] is None and garbage["method"] == "ai_unavailable"
        assert QuizEngine().grade_with_ai(question, "答案")["method"] == "ai_unavailable"
        assert (
            QuizEngine(ai_manager=type("M", (), {"client": None})()).grade_with_ai(question, "答案")["correct"] is None
        )

    @pytest.mark.unit
    def test_ai_failure_degrades(self):
        class _Boom:
            client = object()

            def complete(self, *_args, **_kwargs):
                raise RuntimeError("network down")

        result = QuizEngine(ai_manager=_Boom()).grade_with_ai(_question("short_answer", "x"), "y")

        assert result["method"] == "ai_unavailable"


class TestStudentModelWriteback:
    @pytest.mark.unit
    def test_result_updates_mastery_and_history(self):
        student = StudentModel()
        engine = QuizEngine(student_model=student)
        question = _question("single", "B", ["1", "2"], knowledge_point="加法", cognitive_level="应用")

        assert engine.record_result(question, engine.grade(question, "B")) is True
        assert student.knowledge_mastery["加法"] > 0.3
        assert student.interaction_history[-1]["type"] == "answer_correct"
        assert student.interaction_history[-1]["cognitive_demand"] == 3

        engine.record_result(question, engine.grade(question, "A"))
        assert student.interaction_history[-1]["type"] == "answer_wrong"
        assert engine.recent_success_rate(student) == 0.5

    @pytest.mark.unit
    def test_ungraded_result_is_not_recorded(self):
        student = StudentModel()

        assert (
            QuizEngine(student_model=student).record_result(_question("short_answer", "x"), {"correct": None}) is False
        )
        assert student.total_interactions == 0
        assert QuizEngine().record_result(_question("fill_blank", "1"), {"correct": True}) is False

    @pytest.mark.unit
    def test_difficulty_hint_follows_success_rate(self):
        student = StudentModel()
        engine = QuizEngine(student_model=student)
        assert engine.next_difficulty_hint()

        question = _question("fill_blank", "1")
        for _ in range(4):
            engine.record_result(question, {"correct": True})
        assert "提升" in engine.next_difficulty_hint()

        for _ in range(6):
            engine.record_result(question, {"correct": False})
        assert "降低" in engine.next_difficulty_hint()


class TestQuizToolSchema:
    @pytest.mark.unit
    def test_extended_types_are_accepted(self):
        base = {"knowledge_point": "导数", "question_text": "f(x)=x^2 在 x=1 处的斜率", "explanation": "f'(x)=2x"}
        assert validate_tool_call(
            "generate_math_quiz",
            {**base, "question_type": "multiple_select", "options": ["1", "2", "3"], "correct_answer": "A,C"},
        )[0]
        assert validate_tool_call(
            "generate_math_quiz",
            {**base, "question_type": "short_answer", "options": [], "correct_answer": "切线斜率为 2"},
        )[0]
        assert validate_tool_call(
            "generate_math_quiz",
            {**base, "question_type": "multiple_choice", "options": ["1", "2"], "correct_answer": "B"},
        )[0]

    @pytest.mark.unit
    def test_invalid_quiz_args_are_rejected(self):
        base = {
            "knowledge_point": "导数",
            "question_text": "题干",
            "explanation": "解析",
            "question_type": "multiple_select",
        }
        is_valid, error = validate_tool_call(
            "generate_math_quiz", {**base, "options": ["1", "2"], "correct_answer": ["A", "C"]}
        )
        assert not is_valid and error
        assert validate_tool_call("generate_math_quiz", {**base, "options": ["1", "2"], "correct_answer": "A,C"})[0]
        assert not validate_tool_call("generate_math_quiz", {**base, "options": ["1"], "correct_answer": "A"})[0]
        assert not validate_tool_call("generate_math_quiz", {**base, "options": ["1", ""], "correct_answer": "A"})[0]
        assert not validate_tool_call("generate_math_quiz", {**base, "options": ["1", "2"], "correct_answer": ["A"]})[0]


class TestQuizCardWidget:
    def _card(self, qtbot, quiz_data, student=None):
        from mathlab.ui.quiz_panel import QuizCardWidget

        card = QuizCardWidget(quiz_data, ai_manager=None, student_model=student or StudentModel())
        qtbot.addWidget(card)
        return card

    @pytest.mark.qt
    def test_single_choice_is_graded_locally(self, qtbot):
        student = StudentModel()
        card = self._card(
            qtbot,
            {
                "question_type": "multiple_choice",
                "question_text": "1+1=?",
                "options": ["1", "2"],
                "correct_answer": "B",
                "knowledge_point": "加法",
            },
            student,
        )

        qtbot.mouseClick(card.submit_btn, Qt.MouseButton.LeftButton)
        assert card.result_label.text()  # 未作答：提示先作答

        card.answer_group.buttons()[1].setChecked(True)
        qtbot.mouseClick(card.submit_btn, Qt.MouseButton.LeftButton)

        assert card.submit_btn.property("result") == "correct"
        assert not card.submit_btn.isEnabled()
        assert student.knowledge_mastery["加法"] > 0.3

    @pytest.mark.qt
    def test_multiple_choice_reports_partial(self, qtbot):
        card = self._card(
            qtbot,
            {
                "type": "multiple",
                "question": "选出偶数",
                "options": ["2", "3", "4"],
                "answer": ["A", "C"],
                "knowledge_point": "奇偶性",
            },
        )

        card.option_boxes[0].setChecked(True)
        qtbot.mouseClick(card.submit_btn, Qt.MouseButton.LeftButton)

        assert card.submit_btn.property("result") == "partial"
        assert card.result_label.isVisibleTo(card)

    @pytest.mark.qt
    def test_fill_blank_accepts_equivalent_formula(self, qtbot):
        card = self._card(qtbot, {"type": "fill_blank", "question": "化简 (x+1)^2", "answer": "x^2+2x+1"})

        card.input_field.setText("x^2 + 2*x + 1")
        qtbot.mouseClick(card.submit_btn, Qt.MouseButton.LeftButton)

        assert card.submit_btn.property("result") == "correct"

    @pytest.mark.qt
    def test_short_answer_is_graded_in_background(self, qtbot, monkeypatch):
        from mathlab.core.quiz_engine import QuizEngine

        monkeypatch.setattr(
            QuizEngine,
            "grade_with_ai",
            lambda self, question, answer: {
                "correct": False,
                "partial": False,
                "score": 0.0,
                "method": "ai",
                "reason": "混淆概念",
                "hint": "再看定义",
            },
        )
        card = self._card(
            qtbot, {"type": "short_answer", "question": "说明理由", "answer": "参考答案", "knowledge_point": "证明"}
        )

        card.essay_field.setPlainText("我的理由")
        qtbot.mouseClick(card.submit_btn, Qt.MouseButton.LeftButton)
        assert card.submit_btn.isEnabled() is False

        qtbot.waitUntil(lambda: card.submit_btn.property("result") == "wrong", timeout=5000)
        assert "混淆概念" in card.result_label.text()
        assert "再看定义" in card.result_label.text()

    @pytest.mark.qt
    def test_legacy_quiz_data_keeps_working(self, qtbot):
        card = self._card(
            qtbot,
            {
                "knowledge_point": "Geometry",
                "question_text": "1 + 1 = ?",
                "question_type": "multiple_choice",
                "options": ["1", "2"],
                "correct_answer": "B",
            },
        )

        assert card.quiz_data["type"] == "single"
        assert len(card.answer_group.buttons()) == 2
