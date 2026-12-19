from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from mathlab.core.ai_manager import DRAW_TOOL_SCHEMA
from mathlab.core.async_workers import TaskWorker
from mathlab.core.quiz_engine import QuizEngine, normalize_question
from mathlab.core.student_model import get_student_model_manager
from mathlab.utils.i18n_manager import t


class QuizCardWidget(QWidget):
    """
    动态生成的交互式测验卡片

    支持单选 / 多选 / 填空 / 简答四种题型。选择与填空题本地判分，
    简答题交给后台线程的 AI 判分；判分结果写回学生画像。
    """

    def __init__(self, quiz_data: dict, ai_manager, parent=None, student_model=None):
        super().__init__(parent)
        self.question = normalize_question(quiz_data) or normalize_question(
            {"type": "short_answer", "question": str(quiz_data.get("question_text", "")), "answer": ""}
        )
        self.ai_manager = ai_manager
        self.student_model = student_model
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.engine = QuizEngine(ai_manager=ai_manager, student_model=student_model)
        # 卡片样式由 ui/qss/50_panel_components.qss 的 QuizCardWidget 规则提供（三主题自适应）
        self.setup_ui()

    @property
    def quiz_data(self) -> dict:
        """兼容旧调用方：返回标准化后的题目字典。"""
        return self.question

    def _ensure_student_model(self):
        if self.student_model is None:
            self.student_model = get_student_model_manager().get_model("default")
            self.engine.student_model = self.student_model
        return self.student_model

    def setup_ui(self):
        layout = QVBoxLayout(self)

        # 1. 知识点标签
        kp_label = QLabel(f"🧠 {t('quiz.knowledge_point')}{self.question.get('knowledge_point') or t('quiz.general')}")
        kp_label.setObjectName("knowledge")
        layout.addWidget(kp_label)

        # 2. 题目正文
        q_label = QLabel(self.question.get("question", ""))
        q_label.setObjectName("question")
        q_label.setWordWrap(True)
        layout.addWidget(q_label)

        # 3. 动态作答区
        self.question_type = self.question.get("type", "short_answer")
        self.answer_group = QButtonGroup(self)
        self.answer_group.setExclusive(self.question_type == "single")
        self.option_boxes = []
        self.input_field = None
        self.essay_field = None

        if self.question_type in ("single", "multiple"):
            for i, opt_text in enumerate(self.question.get("options", [])):
                prefix = chr(65 + i)
                if self.question_type == "single":
                    widget = QRadioButton(f"{prefix}. {opt_text}")
                    self.answer_group.addButton(widget, i)
                else:
                    widget = QCheckBox(f"{prefix}. {opt_text}")
                    self.option_boxes.append(widget)
                layout.addWidget(widget)
        elif self.question_type == "fill_blank":
            self.input_field = QLineEdit()
            self.input_field.setPlaceholderText(t("quiz.fill_blank_placeholder"))
            layout.addWidget(self.input_field)
        else:
            self.essay_field = QPlainTextEdit()
            self.essay_field.setPlaceholderText(t("quiz.short_answer_placeholder"))
            self.essay_field.setFixedHeight(72)
            layout.addWidget(self.essay_field)

        # 4. 提交按钮与判分结果
        self.submit_btn = QPushButton(t("quiz.submit"))
        self.submit_btn.setObjectName("submit")
        self.submit_btn.clicked.connect(self.check_answer)
        layout.addWidget(self.submit_btn)

        self.result_label = QLabel("")
        self.result_label.setObjectName("quizResult")
        self.result_label.setWordWrap(True)
        self.result_label.setVisible(False)
        layout.addWidget(self.result_label)

    def _collect_answer(self):
        if self.question_type == "single":
            checked_id = self.answer_group.checkedId()
            return None if checked_id == -1 else chr(65 + checked_id)
        if self.question_type == "multiple":
            picked = [chr(65 + index) for index, box in enumerate(self.option_boxes) if box.isChecked()]
            return picked or None
        if self.input_field is not None:
            text = self.input_field.text().strip()
            return text or None
        if self.essay_field is not None:
            text = self.essay_field.toPlainText().strip()
            return text or None
        return None

    def _lock_inputs(self):
        self.submit_btn.setEnabled(False)
        for widget in (self.input_field, self.essay_field):
            if widget is not None:
                widget.setEnabled(False)
        for radio in self.answer_group.buttons():
            radio.setEnabled(False)
        for box in self.option_boxes:
            box.setEnabled(False)

    def check_answer(self):
        """提交答案：本地可判分的题型立即出结果，简答题转交后台 AI 判分。"""
        user_answer = self._collect_answer()
        if user_answer is None:
            self.result_label.setText(t("quiz.please_answer"))
            self.result_label.setVisible(True)
            return

        self._lock_inputs()
        result = self.engine.grade(self.question, user_answer)
        if result.get("method") == "needs_ai":
            self._pending_answer = user_answer
            self.submit_btn.setText(t("quiz.ai_grading"))
            worker = TaskWorker(self.engine.grade_with_ai, self.question, user_answer)
            worker.signals.finished.connect(self._on_ai_graded)
            worker.signals.error.connect(self._on_ai_grading_failed)
            QThreadPool.globalInstance().start(worker)
            return
        self._apply_result(result, user_answer)

    def _on_ai_graded(self, result: dict):
        self._apply_result(result or {}, getattr(self, "_pending_answer", ""))

    def _on_ai_grading_failed(self, _error_msg: str):
        self._apply_result(
            {"correct": None, "partial": False, "method": "ai_unavailable"}, getattr(self, "_pending_answer", "")
        )

    def _apply_result(self, result: dict, user_answer):
        """展示判分结果、写回学生画像，并在答错时触发可视化讲解。"""
        correct = result.get("correct")
        partial = bool(result.get("partial"))
        if correct is True:
            text_key, result_state = "quiz.result_correct", "correct"
        elif correct is None:
            text_key, result_state = "quiz.result_unavailable", None
        elif partial:
            text_key, result_state = "quiz.result_partial", "partial"
        else:
            text_key, result_state = "quiz.result_wrong", "wrong"

        self.submit_btn.setText(t(text_key))
        if result_state:
            self.submit_btn.setProperty("result", result_state)
        self.submit_btn.style().unpolish(self.submit_btn)
        self.submit_btn.style().polish(self.submit_btn)

        parts = [result.get("reason") or ""]
        if result.get("hint"):
            parts.append(t("quiz.hint_is", hint=result["hint"]))
        if self.engine.record_result(self.question, result):
            parts.append(t("quiz.next_step", hint=self.engine.next_difficulty_hint()))
        self.result_label.setText("\n".join(part for part in parts if part))
        self.result_label.setVisible(True)

        if correct is False:
            self.trigger_visual_explanation(user_answer)

    def trigger_visual_explanation(self, wrong_answer):
        """将错题上下文发送给 AI，要求它讲解并在画布上作图"""
        prompt = f"""
        我在做这道题时答错了：
        【题目】：{self.question.get("question")}
        【我的答案】：{wrong_answer}
        【正确答案】：{self.question.get("answer")}

        请帮我分析我为什么会做错（薄弱点在哪里）。
        为了让我更直观地理解，**请务必调用画图工具（execute_geometry_draw）**，在我的画板上画出一个辅助图形或反例来配合你的讲解。
        """
        if self.ai_manager is None:
            return
        # 画图工具交给 AI 工具面板执行，执行结果会回填给模型继续讲解
        panel = getattr(self.window(), "ai_tools_panel", None)
        on_tool = getattr(panel, "on_tool_call_received", None)
        extra = {"on_tool": on_tool} if callable(on_tool) else {}
        self.ai_manager.ask(
            user_prompt=prompt,
            system_prompt="你是一个极度耐心的数学私教。请指出学生的认知误区，并利用画板视觉化地教授正确概念。",
            tools=[DRAW_TOOL_SCHEMA],
            **extra,
        )
