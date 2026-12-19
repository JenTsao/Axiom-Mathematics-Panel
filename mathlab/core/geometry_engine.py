import json
import logging
import uuid
from collections import defaultdict
from functools import lru_cache

import numpy as np
from PySide6.QtCore import QObject, Signal

# 星号导入用于向后兼容（外部代码可能使用 `from geometry_engine import *`）
# 重新导出所有几何模型类（已拆分到 mathlab.core.models 子包），保持向后兼容
# 现有的 `from mathlab.core.geometry_engine import XXX` 无需修改
from mathlab.core.expression_guard import safe_parse_expr
from mathlab.core.models import *  # noqa: F401, F403
from mathlab.core.models import (
    DAG,
    Circle,
    ConicSection,
    Ellipse,
    FunctionPlot,
    GeometricObject,
    Hyperbola,
    ImplicitPlot,
    Intersection,
    Line,
    Locus,
    Parabola,
    Point,
    PolarPlot,
    Polygon,
    Segment,
    Sphere,
)

# sympy 延迟到约束解析 / 符号求解时再导入（约 0.7s），避免拖慢冷启动。


# 约束表达式中允许使用的数学函数/常量（首次需要时才导入 sympy 构造）
_CONSTRAINT_LOCAL_FUNCS = None


def _get_constraint_local_funcs():
    global _CONSTRAINT_LOCAL_FUNCS
    if _CONSTRAINT_LOCAL_FUNCS is None:
        from sympy import Abs, Eq, cos, exp, log, pi, sin, sqrt, tan

        _CONSTRAINT_LOCAL_FUNCS = {
            "Eq": Eq,
            "sqrt": sqrt,
            "sin": sin,
            "cos": cos,
            "tan": tan,
            "pi": pi,
            "exp": exp,
            "log": log,
            "Abs": Abs,
            "pow": pow,
        }
    return _CONSTRAINT_LOCAL_FUNCS


@lru_cache(maxsize=256)
def _compile_constraint_func(constraint_str: str, var_names: tuple):
    """解析约束表达式并编译为数值函数（编译结果带缓存）。

    交互场景（拖动几何点）会对同一组约束反复调用 solve_constraints，
    而 lambdify 编译单个方程需数十毫秒；表达式与变量不变时直接复用。
    解析或编译失败时返回 None，调用方跳过该约束。
    """
    from sympy import Eq, lambdify, symbols

    local_dict = dict(_get_constraint_local_funcs())
    symbol_seq = []
    for name in var_names:
        sym = symbols(name)
        local_dict[name] = sym
        symbol_seq.append(sym)

    try:
        # [P0 安全加固] 约束字符串同样来自 .mathlab 工程文件，改走统一安全解析入口
        expr = safe_parse_expr(constraint_str, local_dict=local_dict)
        if isinstance(expr, Eq):
            expr = expr.lhs - expr.rhs
        return lambdify(tuple(symbol_seq), expr, "numpy")
    except Exception as e:
        logging.getLogger(__name__).warning(f"Constraint compile failed: {e}")
        return None


class GeometryEngine(QObject):
    # ── Qt 信号定义（替代手写 listener 列表） ───────────────────────────
    object_added = Signal(dict)
    object_updated = Signal(dict)
    object_removed = Signal(object)  # obj_id (str) 或包含 id 的 dict
    geometry_event = Signal(str, object)  # 通用事件：(event_type, data)

    def __init__(self):
        super().__init__()
        self.objects = {}
        self.name_counter = defaultdict(int)
        self._name_set = set()
        # 空闲名称池：删除对象后回收名称，新增时优先复用，避免 while 循环
        self._free_names = defaultdict(list)
        self.dependencies = DAG()
        self._listeners = []  # 向后兼容：旧的回调式监听器
        self._signals_blocked = False
        self._restoring = False  # 快照恢复中标志（撤销栈守卫，见 undo_stack.py）
        self.cas_provider = None
        self.is_draft_mode = False
        self.draft_ids = []

    def validate_commands(self, commands: list):
        """
        带严格逻辑校验的执行器预检。
        如果存在非法引用或逻辑冲突，立即中断并抛出明确的语义错误 ValueError。
        """
        simulated_names = set(obj.name for obj in self.objects.values() if hasattr(obj, "name"))

        for cmd in commands:
            op = cmd.get("cmd")

            if op == "add_point":
                name = cmd.get("name")
                if name:
                    simulated_names.add(name)

            elif op == "add_segment":
                p1, p2 = cmd.get("p1"), cmd.get("p2")
                if p1 not in simulated_names:
                    raise ValueError(f"无法画线：画板上根本不存在名为 '{p1}' 的点。请先添加该点，或检查名称拼写。")
                if p2 not in simulated_names:
                    raise ValueError(f"无法画线：画板上根本不存在名为 '{p2}' 的点。")
                if p1 == p2:
                    raise ValueError(f"无法画线：起点 '{p1}' 和终点 '{p2}' 是同一个点。")

            elif op == "add_circle":
                center = cmd.get("center")
                radius = cmd.get("radius", 0)
                if center not in simulated_names:
                    raise ValueError(f"无法画圆：找不到指定的圆心点 '{center}'。")
                if radius <= 0:
                    raise ValueError(f"无法画圆：半径必须大于 0，当前给定半径为 {radius}。")

            elif op == "add_polygon":
                points = cmd.get("points")
                if not isinstance(points, list) or len(points) < 3:
                    raise ValueError("无法画多边形：至少需要 3 个顶点。")
                for point in points:
                    if point not in simulated_names:
                        raise ValueError(f"无法画多边形：画板上根本不存在名为 '{point}' 的点。")

            elif op not in ["add_point", "add_segment", "add_circle", "add_polygon"]:
                raise ValueError(f"引擎不支持的操作指令：'{op}'，请严格使用工具说明书里的枚举值。")

    def begin_draft(self):
        self.is_draft_mode = True
        self.draft_ids = []

    def commit_draft(self):
        self.is_draft_mode = False
        for obj_id in self.draft_ids:
            obj = self.objects.get(obj_id)
            if obj:
                obj.is_draft = False
                self._notify("object_updated", obj.serialize())
        self.draft_ids.clear()

    def discard_draft(self):
        self.is_draft_mode = False
        # Remove in reverse dependency order
        for obj_id in reversed(self.draft_ids):
            if obj_id in self.objects:
                self.remove_object(obj_id)
        self.draft_ids.clear()

    def set_cas_provider(self, cas_provider):
        self.cas_provider = cas_provider

    def block_signals(self, blocked):
        self._signals_blocked = blocked

    def signals_blocked(self):
        return self._signals_blocked

    def _generate_id(self):
        return str(uuid.uuid4())

    def _register_name(self, name):
        """登记显式指定的对象名，避免自动命名与用户命名冲突。"""
        if not name:
            return name
        self._name_set.add(name)
        for pool in self._free_names.values():
            while name in pool:
                pool.remove(name)
        return name

    def _release_name(self, obj):
        """回收对象名；若仍有同名对象存在则不释放，避免名称集合失真。"""
        name = getattr(obj, "name", None)
        if not name:
            return
        still_used = any(other is not obj and getattr(other, "name", None) == name for other in self.objects.values())
        if still_used:
            return
        self._name_set.discard(name)
        obj_type = getattr(obj, "type", None)
        if obj_type is not None:
            pool = self._free_names[obj_type]
            if name not in pool:
                pool.append(name)

    def _resolve_name(self, obj_type, name):
        """为新增对象确定名称：未指定则自动生成，显式名称需登记防冲突。"""
        if name is None:
            return self._generate_name(obj_type)
        return self._register_name(name)

    def _generate_name(self, obj_type):
        prefix = obj_type[0].upper()
        # 优先从空闲名称池中复用已删除对象的名称（跳过已被显式占用的名字）
        free_list = self._free_names.get(obj_type)
        while free_list:
            name = free_list.pop()
            if name not in self._name_set:
                self._name_set.add(name)
                return name
        # 池为空时使用递增计数器，遇到显式命名占用则继续递增
        while True:
            self.name_counter[obj_type] += 1
            name = f"{prefix}{self.name_counter[obj_type]}"
            if name not in self._name_set:
                self._name_set.add(name)
                return name

    def add_listener(self, listener):
        """注册事件监听器（向后兼容接口）。

        新代码应直接连接 Qt 信号：
            engine.object_added.connect(callback)
            engine.object_updated.connect(callback)
            engine.object_removed.connect(callback)
        旧式回调签名 listener(event_type: str, data: dict) 仍然支持。
        """
        self._listeners.append(listener)

    def remove_listener(self, listener):
        """移除事件监听器。"""
        if listener in self._listeners:
            self._listeners.remove(listener)

    def _notify(self, event_type, data):
        """发射 Qt 信号并通知旧式监听器。"""
        if self._signals_blocked:
            return

        # 撤销栈快照恢复期间：不逐对象广播（避免中间态噪声），仅允许 scene_restored 通过。
        # 「恢复期间不记录，但事件照发」的守卫见 UI_SYSTEM_DESIGN.md §6.3。
        if getattr(self, "_restoring", False) and event_type != "scene_restored":
            return

        if event_type == "object_added" and getattr(self, "is_draft_mode", False):
            obj_id = data.get("id")
            if obj_id:
                obj = self.objects.get(obj_id)
                if obj:
                    obj.is_draft = True
                    data["is_draft"] = True
                    if obj_id not in self.draft_ids:
                        self.draft_ids.append(obj_id)

        # 发射 Qt 信号（新接口）
        if event_type == "object_added":
            self.object_added.emit(data)
        elif event_type == "object_updated":
            self.object_updated.emit(data)
        elif event_type == "object_removed":
            self.object_removed.emit(data)

        # 通用事件信号
        self.geometry_event.emit(event_type, data)

        # 通知旧式回调监听器（向后兼容）
        for listener in self._listeners:
            listener(event_type, data)

    def add_point(self, x=0, y=0, z=0, name=None):
        obj_id = self._generate_id()
        name = self._resolve_name("Point", name)
        point = Point(obj_id, name, x, y, z)  # 传入 z
        self.objects[obj_id] = point
        self._notify("object_added", point.serialize())
        return obj_id

    def add_sphere(self, center_id, radius=1.0, name=None):
        if center_id not in self.objects:
            raise ValueError("Center point not found")
        obj_id = self._generate_id()
        name = self._resolve_name("Sphere", name)
        sphere = Sphere(obj_id, name, center_id, radius)
        self.objects[obj_id] = sphere
        self.dependencies.add_edge(center_id, obj_id)
        sphere.update_coordinates(self)
        self._notify("object_added", sphere.serialize())
        return obj_id

    def add_segment(self, point1_id, point2_id, name=None):
        if point1_id not in self.objects or point2_id not in self.objects:
            raise ValueError("Points not found")

        obj_id = self._generate_id()
        name = self._resolve_name("Segment", name)
        segment = Segment(obj_id, name, point1_id, point2_id)
        self.objects[obj_id] = segment
        self.dependencies.add_edge(point1_id, obj_id)
        self.dependencies.add_edge(point2_id, obj_id)
        segment.update_coordinates(self)
        self._notify("object_added", segment.serialize())
        return obj_id

    def add_line(self, point1_id, point2_id, name=None):
        if point1_id not in self.objects or point2_id not in self.objects:
            raise ValueError("Points not found")

        obj_id = self._generate_id()
        name = self._resolve_name("Line", name)
        line = Line(obj_id, name, point1_id, point2_id)
        self.objects[obj_id] = line
        self.dependencies.add_edge(point1_id, obj_id)
        self.dependencies.add_edge(point2_id, obj_id)
        line.update_coordinates(self)
        self._notify("object_added", line.serialize())
        return obj_id

    def add_intersection(self, obj1_id, obj2_id, index=0, name=None):
        if obj1_id not in self.objects or obj2_id not in self.objects:
            raise ValueError("Objects not found")

        obj_id = self._generate_id()
        name = self._resolve_name("Intersection", name)
        intersection = Intersection(obj_id, name, obj1_id, obj2_id, index)
        self.objects[obj_id] = intersection
        self.dependencies.add_edge(obj1_id, obj_id)
        self.dependencies.add_edge(obj2_id, obj_id)
        intersection.update_coordinates(self)
        self._notify("object_added", intersection.serialize())
        return obj_id

    def add_circle(self, center_id, radius=1.0, name=None):
        if center_id not in self.objects:
            raise ValueError("Center point not found")

        obj_id = self._generate_id()
        name = self._resolve_name("Circle", name)
        circle = Circle(obj_id, name, center_id, radius)
        self.objects[obj_id] = circle
        self.dependencies.add_edge(center_id, obj_id)
        circle.update_coordinates(self)
        self._notify("object_added", circle.serialize())
        return obj_id

    def add_polygon(self, point_ids, name=None):
        for point_id in point_ids:
            if point_id not in self.objects:
                raise ValueError(f"Point {point_id} not found")

        obj_id = self._generate_id()
        name = self._resolve_name("Polygon", name)
        polygon = Polygon(obj_id, name, point_ids)
        self.objects[obj_id] = polygon
        for point_id in point_ids:
            self.dependencies.add_edge(point_id, obj_id)
        polygon.update_coordinates(self)
        self._notify("object_added", polygon.serialize())
        return obj_id

    def add_ellipse(self, center_id, a=2.0, b=1.0, rotation=0, name=None):
        """添加椭圆"""
        if center_id not in self.objects:
            raise ValueError("Center point not found")

        obj_id = self._generate_id()
        name = self._resolve_name("Ellipse", name)
        ellipse = Ellipse(obj_id, name, center_id, a, b, rotation)
        self.objects[obj_id] = ellipse
        self.dependencies.add_edge(center_id, obj_id)
        ellipse.update_coordinates(self)
        self._notify("object_added", ellipse.serialize())
        return obj_id

    def add_hyperbola(self, center_id, a=1.0, b=1.0, rotation=0, name=None):
        """添加双曲线"""
        if center_id not in self.objects:
            raise ValueError("Center point not found")

        obj_id = self._generate_id()
        name = self._resolve_name("Hyperbola", name)
        hyperbola = Hyperbola(obj_id, name, center_id, a, b, rotation)
        self.objects[obj_id] = hyperbola
        self.dependencies.add_edge(center_id, obj_id)
        hyperbola.update_coordinates(self)
        self._notify("object_added", hyperbola.serialize())
        return obj_id

    def add_parabola(self, vertex_id, p=1.0, direction="up", name=None):
        """添加抛物线"""
        if vertex_id not in self.objects:
            raise ValueError("Vertex point not found")

        obj_id = self._generate_id()
        name = self._resolve_name("Parabola", name)
        parabola = Parabola(obj_id, name, vertex_id, p, direction)
        self.objects[obj_id] = parabola
        self.dependencies.add_edge(vertex_id, obj_id)
        parabola.update_coordinates(self)
        self._notify("object_added", parabola.serialize())
        return obj_id

    def add_conic_section(
        self,
        A=1,
        B=0,
        C=1,
        D=0,
        E=0,
        F=-1,
        x_range=(-10, 10),
        y_range=(-10, 10),
        name=None,
    ):
        """添加一般圆锥曲线"""
        obj_id = self._generate_id()
        name = self._resolve_name("ConicSection", name)
        conic = ConicSection(obj_id, name, A, B, C, D, E, F, x_range, y_range)
        conic.generate_points()  # 生成离散点
        self.objects[obj_id] = conic
        self._notify("object_added", conic.serialize())
        return obj_id

    def add_function_plot(self, expression, x_range=(-10, 10), num_points=500, name=None):
        """添加显函数绘图 y=f(x)"""
        obj_id = self._generate_id()
        name = self._resolve_name("FunctionPlot", name)
        func_plot = FunctionPlot(obj_id, name, expression, x_range, num_points)
        self.objects[obj_id] = func_plot
        self._notify("object_added", func_plot.serialize())
        return obj_id

    def add_implicit_plot(
        self,
        expression,
        x_range=(-10, 10),
        y_range=(-10, 10),
        resolution=400,
        name=None,
    ):
        """添加隐函数绘图 f(x,y)=0"""
        obj_id = self._generate_id()
        name = self._resolve_name("ImplicitPlot", name)
        impl_plot = ImplicitPlot(obj_id, name, expression, x_range, y_range, resolution)
        self.objects[obj_id] = impl_plot
        self._notify("object_added", impl_plot.serialize())
        return obj_id

    def add_polar_plot(self, expression, theta_range=(0, 2 * np.pi), num_points=500, name=None):
        """添加极坐标绘图 r=f(θ)"""
        obj_id = self._generate_id()
        name = self._resolve_name("PolarPlot", name)
        polar_plot = PolarPlot(obj_id, name, expression, theta_range, num_points)
        self.objects[obj_id] = polar_plot
        self._notify("object_added", polar_plot.serialize())
        return obj_id

    def add_locus(self, tracer_point_id, driver_point_id, max_points=1000, name=None):
        """添加动点轨迹追踪器"""
        if tracer_point_id not in self.objects or driver_point_id not in self.objects:
            raise ValueError("Tracer or driver point not found")

        obj_id = self._generate_id()
        name = self._resolve_name("Locus", name)
        locus = Locus(obj_id, name, tracer_point_id, driver_point_id, max_points)
        self.objects[obj_id] = locus
        self.dependencies.add_edge(tracer_point_id, obj_id)
        self.dependencies.add_edge(driver_point_id, obj_id)
        self._notify("object_added", locus.serialize())
        return obj_id

    def update_locus(self, locus_id):
        """更新轨迹：添加当前追踪点位置"""
        if locus_id not in self.objects:
            return

        locus = self.objects[locus_id]
        if locus.type != "Locus":
            return

        tracer = self.objects.get(locus.tracer_point_id)
        if tracer:
            locus.add_trail_point(tracer.coordinates["x"], tracer.coordinates["y"])
            self._notify("object_updated", locus.serialize())

    def remove_object(self, obj_id):
        if obj_id not in self.objects:
            return

        # get_dependents 返回拓扑序（父→子），reversed 后保证叶子先删。
        all_dependents = self.dependencies.get_dependents(obj_id)
        for dep_id in reversed(all_dependents):
            if dep_id in self.objects:
                dep_obj = self.objects[dep_id]
                self._release_name(dep_obj)
                self.dependencies.remove_node(dep_id)
                self._notify("object_removed", dep_id)
                del self.objects[dep_id]

        obj = self.objects[obj_id]
        self._release_name(obj)
        self.dependencies.remove_node(obj_id)
        self._notify("object_removed", obj_id)
        del self.objects[obj_id]

    def update_point(self, obj_id, x=None, y=None, z=None):
        if obj_id not in self.objects:
            return

        point = self.objects[obj_id]
        if x is not None:
            point.coordinates["x"] = x
        if y is not None:
            point.coordinates["y"] = y
        if z is not None:
            point.coordinates["z"] = z

        dependents = self.dependencies.get_dependents(obj_id)
        for dep_id in dependents:
            dep_obj = self.objects.get(dep_id)  # 安全获取，避免已删除对象 KeyError
            if dep_obj is None:
                continue
            dep_obj.update_coordinates(self)
            self._notify("object_updated", dep_obj.serialize())

        self._notify("object_updated", point.serialize())

    def get_object(self, obj_id):
        return self.objects.get(obj_id)

    def get_all_objects(self):
        return list(self.objects.values())

    def get_objects_by_type(self, obj_type):
        return [obj for obj in self.objects.values() if obj.type == obj_type]

    def solve_constraints(self):
        import numpy as np
        from scipy.optimize import least_squares
        from sympy import Eq, lambdify, symbols

        variables = []
        var_names = []
        var_to_idx = {}
        constraints = []

        points = list(self.get_objects_by_type("Point"))

        # 每个点只创建一次符号：原实现在约束循环里对全部点重复构造 symbols，
        # 点/约束较多时是 O(N×M) 次 SymPy 调用。
        for point in points:
            safe_id = point.id.replace("-", "_")
            x_sym = symbols(f"x_{safe_id}")
            y_sym = symbols(f"y_{safe_id}")
            z_sym = symbols(f"z_{safe_id}")  # 1. 注册 z_sym

            var_to_idx[(point.id, "x")] = len(variables)
            var_to_idx[(point.id, "y")] = len(variables) + 1
            var_to_idx[(point.id, "z")] = len(variables) + 2  # 2. 索引映射
            variables.extend([x_sym, y_sym, z_sym])
            # 3. 记录变量名（含 z），供约束解析/编译使用
            var_names.extend([f"x_{safe_id}", f"y_{safe_id}", f"z_{safe_id}"])

        for obj in self.objects.values():
            constraints.extend(obj.constraints)

        if not constraints or not variables:
            return None

        # 将约束一次性编译为数值函数。
        # 原实现在每次迭代中执行 subs()+evalf()（SymPy 纯 Python 运算），
        # least_squares 每次迭代都要对全部方程求值，是约束求解的主要瓶颈；
        # lambdify 编译后单次求值降至微秒级，且编译结果带缓存，
        # 拖动几何点时反复求解无需重复编译。
        var_names_tuple = tuple(var_names)
        numeric_funcs = []
        for constraint in constraints:
            if isinstance(constraint, str):
                fn = _compile_constraint_func(constraint, var_names_tuple)
            else:
                try:
                    eq_expr = constraint.lhs - constraint.rhs if isinstance(constraint, Eq) else constraint
                    fn = lambdify(tuple(variables), eq_expr, "numpy")
                except Exception:
                    fn = None
            if fn is not None:
                numeric_funcs.append(fn)

        if not numeric_funcs:
            return None

        def objective(x):
            """返回残差向量。least_squares 允许方程数与变量数不等，
            即使系统欠约束（方程 < 变量）或过约束（方程 > 变量），
            也能返回最小二乘意义上的最优解，而 fsolve 在这种情况下
            会直接抛出 shape mismatch 异常导致崩溃。"""
            result = []
            for fn in numeric_funcs:
                if fn is None:
                    result.append(0.0)
                    continue
                try:
                    val = float(fn(*x))
                except Exception:
                    # 求值失败时残差记为 0，避免优化器被异常打断
                    val = 0.0
                result.append(val if np.isfinite(val) else 0.0)

            return np.array(result, dtype=float)

        initial_guess = []
        for point in points:
            initial_guess.append(point.coordinates.get("x", 0.0))
            initial_guess.append(point.coordinates.get("y", 0.0))
            initial_guess.append(point.coordinates.get("z", 0.0))  # 4. 初始猜测值

        try:
            # 自动选择 least_squares 算法：
            # - 'lm' (Levenberg-Marquardt)：要求方程数 ≥ 变量数，适合过约束/适定
            # - 'trf' (Trust Region Reflective)：兼容欠约束（方程数 < 变量数）
            n_eq = len(numeric_funcs)
            n_var = len(variables)
            method = "lm" if n_eq >= n_var else "trf"
            result_obj = least_squares(objective, np.array(initial_guess), method=method)
            # least_squares 返回的 OptimizeResult 没有 .success 字段，
            # 使用 .status 判断：< 0 表示失败
            if result_obj.status < 0:
                return {
                    "success": False,
                    "error": f"Solver failed (status={result_obj.status})",
                }

            result = result_obj.x

            for point in points:
                x_idx = var_to_idx.get((point.id, "x"))
                y_idx = var_to_idx.get((point.id, "y"))
                z_idx = var_to_idx.get((point.id, "z"))
                if x_idx is not None and y_idx is not None and z_idx is not None:
                    # 5. 更新点坐标
                    try:
                        x_val = float(result[x_idx])
                        y_val = float(result[y_idx])
                        z_val = float(result[z_idx])
                        self.update_point(point.id, x=x_val, y=y_val, z=z_val)
                    except Exception:
                        pass

            return {"success": True, "solution": result.tolist()}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def add_constraint(self, obj_id, constraint):
        if obj_id not in self.objects:
            return {"success": False, "error": "Object not found"}

        obj = self.objects[obj_id]
        obj.constraints.append(constraint)
        self._notify("object_updated", obj.serialize())
        return {"success": True}

    def remove_constraint(self, obj_id, constraint):
        if obj_id not in self.objects:
            return {"success": False, "error": "Object not found"}

        obj = self.objects[obj_id]
        if constraint in obj.constraints:
            obj.constraints.remove(constraint)
            self._notify("object_updated", obj.serialize())
            return {"success": True}
        return {"success": False, "error": "Constraint not found"}

    def serialize_all(self):
        return {
            "objects": {obj_id: obj.serialize() for obj_id, obj in self.objects.items()},
            "name_counter": dict(self.name_counter),
        }

    # ── 撤销栈支持：整场景快照（UI_SYSTEM_DESIGN.md §6.3，最小增量） ──────

    def snapshot(self):
        """导出全场景不可变快照（复用 GeometricObject.serialize()，零新协议）。

        Returns:
            GeometrySnapshot：objects（JSON 文本，保证不可变）+ DAG 边 +
            命名计数器 + 空闲名称池。
        """
        from mathlab.core.undo_stack import GeometrySnapshot  # 局部导入规避循环

        objects = tuple(
            (obj_id, json.dumps(obj.serialize(), ensure_ascii=False, sort_keys=True))
            for obj_id, obj in self.objects.items()
        )
        edges = tuple(
            sorted(
                (parent, child)
                for parent, children in self.dependencies.graph.items()
                for child in children
                if parent in self.objects and child in self.objects
            )
        )
        name_counters = tuple(sorted((k, v) for k, v in self.name_counter.items()))
        free_names = tuple((k, tuple(v)) for k, v in self._free_names.items())
        return GeometrySnapshot(objects=objects, edges=edges, name_counters=name_counters, free_names=free_names)

    def restore_snapshot(self, snap):
        """按拓扑序重建整场景（objects + DAG + 命名计数器 + 空闲名称池）。

        恢复期间置 ``self._restoring = True``（抑制撤销记录器自捕获），
        结束后发 ``scene_restored`` 事件，由 SignalsMixin 全量 resync UI。
        """
        import json as _json
        from collections import deque as _deque

        from mathlab.core.models import DAG, GeometricObject
        from mathlab.core.undo_stack import GeometrySnapshot  # noqa: F401 — 类型标注用

        if not isinstance(snap, GeometrySnapshot):
            raise TypeError("restore_snapshot expects a GeometrySnapshot")

        self._restoring = True
        try:
            self.objects.clear()
            self._name_set.clear()
            self._free_names = defaultdict(list, {k: list(v) for k, v in snap.free_names})
            self.name_counter = defaultdict(int, dict(snap.name_counters))
            self.dependencies = DAG()

            # Kahn 拓扑排序：保证父节点先于子节点重建（update_coordinates 需要依赖就绪）
            payloads = dict(snap.objects)
            indegree = {obj_id: 0 for obj_id in payloads}
            children_map = defaultdict(list)
            for parent, child in snap.edges:
                if parent in payloads and child in payloads:
                    children_map[parent].append(child)
                    indegree[child] += 1

            queue = _deque(obj_id for obj_id, deg in indegree.items() if deg == 0)
            topo_order = []
            while queue:
                obj_id = queue.popleft()
                topo_order.append(obj_id)
                for child in children_map.get(obj_id, ()):
                    indegree[child] -= 1
                    if indegree[child] == 0:
                        queue.append(child)

            # 环路兜底：理论上 DAG 不可能有环；如有遗漏节点补齐
            if len(topo_order) < len(payloads):
                topo_order.extend(oid for oid in payloads if oid not in set(topo_order))

            # 按**快照插入序**重建对象（保证 snapshot→restore→snapshot 幂等）；
            # 拓扑序仅用于后续坐标刷新（update_coordinates 需要依赖就绪）
            for obj_id, payload in payloads.items():
                obj = GeometricObject.deserialize(_json.loads(payload))
                self.objects[obj_id] = obj
                self._name_set.add(obj.name)

            for parent, child in snap.edges:
                if parent in self.objects and child in self.objects:
                    try:
                        self.dependencies.add_edge(parent, child)
                    except ValueError:
                        logging.getLogger(__name__).warning("快照恢复：跳过异常边 %s → %s", parent, child)

            # 依赖其他节点的几何对象刷新坐标（与 deserialize_all 相同的类型清单，
            # 按拓扑序执行避免读取脏数据）
            for obj_id in topo_order:
                obj = self.objects.get(obj_id)
                if obj is not None and hasattr(obj, "update_coordinates"):
                    if type(obj).__name__ in (
                        "Segment",
                        "Circle",
                        "Polygon",
                        "Ellipse",
                        "Hyperbola",
                        "Parabola",
                        "Locus",
                        "Line",
                        "Ray",
                        "Intersection",
                        "Sphere",
                    ):
                        obj.update_coordinates(self)
        finally:
            self._restoring = False

        self._notify("scene_restored", {"count": len(self.objects)})

    def deserialize_all(self, data):
        self.objects.clear()
        self._name_set.clear()
        self._free_names.clear()
        self.name_counter = defaultdict(int, data.get("name_counter", {}))
        self.dependencies = DAG()

        for obj_id, obj_data in data.get("objects", {}).items():
            obj = GeometricObject.deserialize(obj_data)
            self.objects[obj_id] = obj
            self._name_set.add(obj.name)
            for dep in obj.depends_on:
                self.dependencies.add_edge(dep, obj_id)

        for obj in self.objects.values():
            if hasattr(obj, "update_coordinates"):
                # 所有依赖其他节点（点）的几何对象都需要刷新坐标，
                # 否则反序列化时这些对象会停留在初始默认值。
                if type(obj).__name__ in (
                    "Segment",
                    "Circle",
                    "Polygon",
                    "Ellipse",
                    "Hyperbola",
                    "Parabola",
                    "Locus",
                    "Line",
                    "Ray",
                    "Intersection",
                    "Sphere",
                ):
                    obj.update_coordinates(self)
            self._notify("object_added", obj.serialize())

    def clear(self):
        self.objects.clear()
        self._name_set.clear()
        self._free_names.clear()
        self.name_counter.clear()
        self.dependencies = DAG()
        self._notify("canvas_cleared", None)
