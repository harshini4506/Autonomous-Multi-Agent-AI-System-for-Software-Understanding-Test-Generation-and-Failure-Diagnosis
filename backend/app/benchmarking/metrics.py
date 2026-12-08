from typing import Dict, Any, List

class BenchmarkMetrics:
    """
    Standardized research evaluation metrics defined in Section 9 of specification.
    Calculates explicit empirical metrics without invented values.
    """

    @staticmethod
    def calculate_test_validity_rate(total_generated: int, valid_syntax_count: int) -> float:
        """Rate of generated tests that parse and form valid executable test syntax."""
        if total_generated <= 0:
            return 0.0
        return round((valid_syntax_count / total_generated) * 100.0, 2)

    @staticmethod
    def calculate_execution_pass_rate(total_executed: int, passed_count: int) -> float:
        """Percentage of tests executed that passed cleanly."""
        if total_executed <= 0:
            return 0.0
        return round((passed_count / total_executed) * 100.0, 2)

    @staticmethod
    def calculate_mutation_detection_rate(total_mutants: int, killed_mutants: int) -> float:
        """Mutants detected by failing tests divided by eligible non-equivalent mutations."""
        if total_mutants <= 0:
            return 0.0
        return round((killed_mutants / total_mutants) * 100.0, 2)

    @staticmethod
    def calculate_diagnosis_accuracy(labeled_failures: int, correct_diagnoses: int) -> float:
        """Correctly classified failures divided by evaluated failures."""
        if labeled_failures <= 0:
            return 0.0
        return round((correct_diagnoses / labeled_failures) * 100.0, 2)

    @staticmethod
    def calculate_repair_success_rate(eligible_repair_attempts: int, verified_repairs: int) -> float:
        """Repairs that successfully verify against test & regression suites."""
        if eligible_repair_attempts <= 0:
            return 0.0
        return round((verified_repairs / eligible_repair_attempts) * 100.0, 2)

    @staticmethod
    def calculate_regression_rate(total_repairs: int, regressions_introduced: int) -> float:
        """Repairs introducing new regressions divided by repairs evaluated."""
        if total_repairs <= 0:
            return 0.0
        return round((regressions_introduced / total_repairs) * 100.0, 2)

    @staticmethod
    def format_summary_metrics(
        config_name: str,
        total_tests: int,
        syntax_valid: int,
        passed_tests: int,
        failed_tests: int,
        line_cov: float,
        mutants_evaluated: int,
        mutants_killed: int,
        repairs_attempted: int,
        repairs_verified: int,
        execution_time_sec: float
    ) -> Dict[str, Any]:
        return {
            "configuration": config_name,
            "test_validity_rate_pct": BenchmarkMetrics.calculate_test_validity_rate(total_tests, syntax_valid),
            "execution_pass_rate_pct": BenchmarkMetrics.calculate_execution_pass_rate(total_tests, passed_tests),
            "line_coverage_pct": round(line_cov, 2),
            "mutation_detection_rate_pct": BenchmarkMetrics.calculate_mutation_detection_rate(mutants_evaluated, mutants_killed),
            "repair_success_rate_pct": BenchmarkMetrics.calculate_repair_success_rate(repairs_attempted, repairs_verified),
            "execution_time_seconds": round(execution_time_sec, 2),
            "total_tests": total_tests,
            "passed_tests": passed_tests,
            "failed_tests": failed_tests
        }
