"""Extended DB schema for the web coach: OA bank, scenarios, sessions, action items, gap cards."""

import json
import sqlite3
from pathlib import Path

from .db import DB_DIR, create_tables, seed_concepts

# ---------------------------------------------------------------------------
# OA question bank — LeetCode easy & medium, frequently asked in AI/MLE interviews
# ---------------------------------------------------------------------------

OA_QUESTIONS: list[dict] = [
    # ── Easy ──────────────────────────────────────────────────────────────
    {
        "id": "two-sum",
        "title": "Two Sum",
        "difficulty": "easy",
        "category": "arrays",
        "description": (
            "Given an array of integers nums and an integer target, return the indices "
            "of the two numbers that add up to target. Each input has exactly one solution "
            "and you may not use the same element twice. Return the answer in any order."
        ),
        "examples": [
            {"input": "nums = [2,7,11,15], target = 9", "output": "[0,1]"},
            {"input": "nums = [3,2,4], target = 6", "output": "[1,2]"},
        ],
        "hints": ["A hash map lets you check complements in O(1)."],
        "tags": ["hash_table", "array"],
    },
    {
        "id": "valid-parentheses",
        "title": "Valid Parentheses",
        "difficulty": "easy",
        "category": "stack",
        "description": (
            "Given a string s containing just the characters '(', ')', '{', '}', '[' and ']', "
            "determine if the input string is valid. An input string is valid if open brackets "
            "are closed by the same type and in the correct order."
        ),
        "examples": [
            {"input": 's = "()"', "output": "true"},
            {"input": 's = "([)]"', "output": "false"},
        ],
        "hints": ["Use a stack to track unmatched opening brackets."],
        "tags": ["stack", "string"],
    },
    {
        "id": "merge-two-sorted-lists",
        "title": "Merge Two Sorted Lists",
        "difficulty": "easy",
        "category": "linked_lists",
        "description": (
            "Merge two sorted linked lists into one sorted list by splicing the nodes. "
            "Return the head of the merged list."
        ),
        "examples": [
            {"input": "l1 = [1,2,4], l2 = [1,3,4]", "output": "[1,1,2,3,4,4]"},
        ],
        "hints": ["Use a dummy head node and compare values iteratively."],
        "tags": ["linked_list", "recursion"],
    },
    {
        "id": "best-time-buy-sell-stock",
        "title": "Best Time to Buy and Sell Stock",
        "difficulty": "easy",
        "category": "arrays",
        "description": (
            "Given an array prices where prices[i] is the stock price on day i, "
            "find the maximum profit from one buy and one sell. If no profit is possible, return 0."
        ),
        "examples": [
            {"input": "prices = [7,1,5,3,6,4]", "output": "5", "explanation": "Buy day 2 (1), sell day 5 (6)."},
        ],
        "hints": ["Track the minimum price seen so far while scanning left to right."],
        "tags": ["array", "dynamic_programming"],
    },
    {
        "id": "maximum-subarray",
        "title": "Maximum Subarray",
        "difficulty": "easy",
        "category": "dynamic_programming",
        "description": (
            "Given an integer array nums, find the subarray with the largest sum and return its sum."
        ),
        "examples": [
            {"input": "nums = [-2,1,-3,4,-1,2,1,-5,4]", "output": "6", "explanation": "[4,-1,2,1]"},
        ],
        "hints": ["Kadane's algorithm: reset running sum when it goes negative."],
        "tags": ["array", "dynamic_programming", "divide_and_conquer"],
    },
    {
        "id": "climbing-stairs",
        "title": "Climbing Stairs",
        "difficulty": "easy",
        "category": "dynamic_programming",
        "description": (
            "You are climbing a staircase that takes n steps. Each time you can climb 1 or 2 steps. "
            "How many distinct ways can you climb to the top?"
        ),
        "examples": [
            {"input": "n = 3", "output": "3", "explanation": "1+1+1, 1+2, 2+1"},
        ],
        "hints": ["The answer follows the Fibonacci recurrence."],
        "tags": ["dynamic_programming", "math"],
    },
    {
        "id": "contains-duplicate",
        "title": "Contains Duplicate",
        "difficulty": "easy",
        "category": "arrays",
        "description": (
            "Given an integer array nums, return true if any value appears at least twice, false if every element is distinct."
        ),
        "examples": [
            {"input": "nums = [1,2,3,1]", "output": "true"},
            {"input": "nums = [1,2,3,4]", "output": "false"},
        ],
        "hints": ["A set gives O(1) lookup for duplicates."],
        "tags": ["array", "hash_table", "sorting"],
    },
    # ── Medium ────────────────────────────────────────────────────────────
    {
        "id": "three-sum",
        "title": "3Sum",
        "difficulty": "medium",
        "category": "arrays",
        "description": (
            "Given an integer array nums, return all unique triplets [nums[i], nums[j], nums[k]] "
            "such that i != j != k and nums[i] + nums[j] + nums[k] == 0. No duplicate triplets."
        ),
        "examples": [
            {"input": "nums = [-1,0,1,2,-1,-4]", "output": "[[-1,-1,2],[-1,0,1]]"},
        ],
        "hints": ["Sort first, then fix one element and use two pointers for the remaining pair."],
        "tags": ["array", "two_pointers", "sorting"],
    },
    {
        "id": "longest-substring-no-repeat",
        "title": "Longest Substring Without Repeating Characters",
        "difficulty": "medium",
        "category": "strings",
        "description": (
            "Given a string s, find the length of the longest substring without repeating characters."
        ),
        "examples": [
            {"input": 's = "abcabcbb"', "output": "3", "explanation": '"abc"'},
        ],
        "hints": ["Sliding window with a set tracking characters in the current window."],
        "tags": ["hash_table", "string", "sliding_window"],
    },
    {
        "id": "container-with-most-water",
        "title": "Container With Most Water",
        "difficulty": "medium",
        "category": "arrays",
        "description": (
            "Given n non-negative integers height[i] representing vertical lines, "
            "find two lines that together with the x-axis form a container holding the most water."
        ),
        "examples": [
            {"input": "height = [1,8,6,2,5,4,8,3,7]", "output": "49"},
        ],
        "hints": ["Two pointers from both ends; move the shorter side inward."],
        "tags": ["array", "two_pointers", "greedy"],
    },
    {
        "id": "group-anagrams",
        "title": "Group Anagrams",
        "difficulty": "medium",
        "category": "strings",
        "description": (
            "Given an array of strings strs, group the anagrams together. "
            "An anagram is a word formed by rearranging the letters of another word."
        ),
        "examples": [
            {
                "input": 'strs = ["eat","tea","tan","ate","nat","bat"]',
                "output": '[["bat"],["nat","tan"],["ate","eat","tea"]]',
            },
        ],
        "hints": ["Use sorted characters as a hash key for each group."],
        "tags": ["hash_table", "string", "sorting"],
    },
    {
        "id": "top-k-frequent-elements",
        "title": "Top K Frequent Elements",
        "difficulty": "medium",
        "category": "arrays",
        "description": (
            "Given an integer array nums and an integer k, return the k most frequent elements. "
            "Answer may be returned in any order."
        ),
        "examples": [
            {"input": "nums = [1,1,1,2,2,3], k = 2", "output": "[1,2]"},
        ],
        "hints": ["Count frequencies, then use a min-heap of size k or bucket sort."],
        "tags": ["hash_table", "heap", "bucket_sort"],
    },
    {
        "id": "product-except-self",
        "title": "Product of Array Except Self",
        "difficulty": "medium",
        "category": "arrays",
        "description": (
            "Given an integer array nums, return an array answer where answer[i] is the product "
            "of all elements of nums except nums[i]. Solve in O(n) without division."
        ),
        "examples": [
            {"input": "nums = [1,2,3,4]", "output": "[24,12,8,6]"},
        ],
        "hints": ["Build prefix products left-to-right, then suffix products right-to-left."],
        "tags": ["array", "prefix_sum"],
    },
    {
        "id": "binary-tree-level-order",
        "title": "Binary Tree Level Order Traversal",
        "difficulty": "medium",
        "category": "trees",
        "description": (
            "Given the root of a binary tree, return the level order traversal of its nodes' values "
            "(i.e., from left to right, level by level)."
        ),
        "examples": [
            {"input": "root = [3,9,20,null,null,15,7]", "output": "[[3],[9,20],[15,7]]"},
        ],
        "hints": ["BFS with a queue; process one level at a time."],
        "tags": ["tree", "bfs"],
    },
    {
        "id": "course-schedule",
        "title": "Course Schedule",
        "difficulty": "medium",
        "category": "graphs",
        "description": (
            "There are numCourses courses labeled 0 to numCourses-1. You are given prerequisites "
            "pairs [a, b] meaning you must take b before a. Return true if you can finish all courses."
        ),
        "examples": [
            {"input": "numCourses = 2, prerequisites = [[1,0]]", "output": "true"},
            {"input": "numCourses = 2, prerequisites = [[1,0],[0,1]]", "output": "false"},
        ],
        "hints": ["Detect cycles in a directed graph via topological sort (Kahn's or DFS)."],
        "tags": ["graph", "topological_sort", "bfs", "dfs"],
    },
    {
        "id": "lru-cache",
        "title": "LRU Cache",
        "difficulty": "medium",
        "category": "design",
        "description": (
            "Design a data structure that follows the constraints of a Least Recently Used (LRU) cache. "
            "Implement get(key) and put(key, value), each running in O(1) average time."
        ),
        "examples": [
            {
                "input": 'LRUCache(2), put(1,1), put(2,2), get(1)->1, put(3,3), get(2)->-1',
                "output": "get(1)=1, get(2)=-1",
            },
        ],
        "hints": ["Combine a hash map with a doubly-linked list."],
        "tags": ["hash_table", "linked_list", "design"],
    },
    {
        "id": "merge-intervals",
        "title": "Merge Intervals",
        "difficulty": "medium",
        "category": "arrays",
        "description": (
            "Given an array of intervals where intervals[i] = [start_i, end_i], merge all overlapping intervals "
            "and return an array of non-overlapping intervals."
        ),
        "examples": [
            {"input": "intervals = [[1,3],[2,6],[8,10],[15,18]]", "output": "[[1,6],[8,10],[15,18]]"},
        ],
        "hints": ["Sort by start time, then merge greedily."],
        "tags": ["array", "sorting"],
    },
    {
        "id": "coin-change",
        "title": "Coin Change",
        "difficulty": "medium",
        "category": "dynamic_programming",
        "description": (
            "Given an integer array coins representing coin denominations and an amount, "
            "return the fewest coins needed to make that amount. Return -1 if impossible."
        ),
        "examples": [
            {"input": "coins = [1,5,11], amount = 15", "output": "3", "explanation": "5+5+5"},
        ],
        "hints": ["Bottom-up DP: dp[i] = min coins for amount i."],
        "tags": ["dynamic_programming", "bfs"],
    },
    {
        "id": "number-of-islands",
        "title": "Number of Islands",
        "difficulty": "medium",
        "category": "graphs",
        "description": (
            "Given an m x n 2D binary grid where '1' is land and '0' is water, "
            "count the number of islands. An island is surrounded by water and formed "
            "by connecting adjacent lands horizontally or vertically."
        ),
        "examples": [
            {
                "input": 'grid = [["1","1","0"],["1","1","0"],["0","0","1"]]',
                "output": "2",
            },
        ],
        "hints": ["DFS/BFS from each unvisited '1', marking visited cells."],
        "tags": ["graph", "dfs", "bfs", "matrix"],
    },
    {
        "id": "validate-bst",
        "title": "Validate Binary Search Tree",
        "difficulty": "medium",
        "category": "trees",
        "description": (
            "Given the root of a binary tree, determine if it is a valid binary search tree (BST). "
            "A valid BST has left subtree values strictly less and right subtree values strictly greater."
        ),
        "examples": [
            {"input": "root = [2,1,3]", "output": "true"},
            {"input": "root = [5,1,4,null,null,3,6]", "output": "false"},
        ],
        "hints": ["In-order traversal of a valid BST is strictly increasing, or pass min/max bounds recursively."],
        "tags": ["tree", "dfs", "bst"],
    },
]

# ---------------------------------------------------------------------------
# AI/MLE scenario bank
# ---------------------------------------------------------------------------

SCENARIOS: list[dict] = [
    {
        "id": "model-serving-latency",
        "title": "Model Serving: Latency vs Cost",
        "category": "system_design",
        "description": (
            "Your team deploys a transformer model (1.3B params) behind a REST API. "
            "P99 latency is 1.8s but the SLA requires 500ms. GPU instances cost $3.50/hr. "
            "Propose a plan to meet the SLA. Discuss tradeoffs between model distillation, "
            "quantization, batching strategies, caching, and horizontal scaling."
        ),
        "rubric_dimensions": {
            "problem_framing": "Identifies the bottleneck (compute vs I/O vs queue)",
            "tradeoff_reasoning": "Compares at least 3 approaches with cost/accuracy tradeoffs",
            "prod_constraints": "Addresses deployment rollout, fallback, and monitoring",
            "verification_plan": "Proposes load test methodology and success metrics",
        },
    },
    {
        "id": "feature-store-design",
        "title": "Real-Time Feature Store Design",
        "category": "system_design",
        "description": (
            "Design a feature store that serves both batch (training) and real-time (inference) "
            "features for an e-commerce recommendation system. The system must handle 50K QPS "
            "at P99 < 10ms for online serving while ensuring training/serving feature parity."
        ),
        "rubric_dimensions": {
            "problem_framing": "Separates batch vs online serving requirements clearly",
            "tradeoff_reasoning": "Compares storage backends (Redis, DynamoDB, Feast) with rationale",
            "prod_constraints": "Addresses schema evolution, backfill, and consistency guarantees",
            "verification_plan": "Plans for feature drift detection and data quality checks",
        },
    },
    {
        "id": "ab-testing-ml",
        "title": "A/B Testing for ML Models",
        "category": "experimentation",
        "description": (
            "Your search ranking model was retrained on 3 months of new data. "
            "Design an A/B test to validate it improves relevance without hurting revenue. "
            "The model serves 10M queries/day. Address sample size, metrics, guardrails, "
            "and the decision framework for ship/no-ship."
        ),
        "rubric_dimensions": {
            "problem_framing": "Distinguishes online metrics from offline eval metrics",
            "tradeoff_reasoning": "Balances statistical power, test duration, and risk",
            "prod_constraints": "Handles novelty effects, segment leakage, traffic allocation",
            "verification_plan": "Defines primary/guardrail metrics and rollback triggers",
        },
    },
    {
        "id": "model-drift-debugging",
        "title": "Debugging Production Model Drift",
        "category": "debugging",
        "description": (
            "A fraud detection model's precision dropped from 0.92 to 0.78 over 6 weeks "
            "with no code changes. Investigate and propose a remediation plan. "
            "Consider data drift, concept drift, upstream pipeline changes, "
            "and label quality degradation."
        ),
        "rubric_dimensions": {
            "problem_framing": "Systematically narrows down drift source (data vs concept vs pipeline)",
            "tradeoff_reasoning": "Compares retraining vs patching vs feature engineering fixes",
            "prod_constraints": "Considers regulatory impact of false positives/negatives in fraud",
            "verification_plan": "Proposes monitoring dashboards and alerting thresholds",
        },
    },
    {
        "id": "rag-pipeline-design",
        "title": "Production RAG System Design",
        "category": "system_design",
        "description": (
            "Design a Retrieval-Augmented Generation system for an internal knowledge base "
            "(50K documents, updated daily). Users ask natural language questions and expect "
            "sourced answers. Address chunking strategy, embedding model selection, "
            "retrieval ranking, and answer quality evaluation."
        ),
        "rubric_dimensions": {
            "problem_framing": "Identifies retrieval quality as the primary bottleneck, not generation",
            "tradeoff_reasoning": "Compares chunking strategies, reranking approaches, and hybrid search",
            "prod_constraints": "Handles document freshness, access control, and citation accuracy",
            "verification_plan": "Plans for retrieval recall measurement and end-to-end eval",
        },
    },
    {
        "id": "training-pipeline-scale",
        "title": "Scaling Training Pipeline",
        "category": "infrastructure",
        "description": (
            "Your fine-tuning pipeline runs on 1 A100 GPU and takes 18 hours per run. "
            "The team wants to iterate faster (< 3 hours) and scale to 8-64 GPUs. "
            "Discuss data parallelism, model parallelism, communication overhead, "
            "checkpointing, and cost-efficiency tradeoffs."
        ),
        "rubric_dimensions": {
            "problem_framing": "Profiles where time is spent (data loading, compute, communication)",
            "tradeoff_reasoning": "Compares DDP, FSDP, DeepSpeed, and pipeline parallelism",
            "prod_constraints": "Addresses fault tolerance, spot instances, and reproducibility",
            "verification_plan": "Proposes scaling efficiency metrics and convergence validation",
        },
    },
    {
        "id": "ml-monitoring-alerting",
        "title": "ML Model Monitoring & Alerting",
        "category": "operations",
        "description": (
            "Design a monitoring system for 12 ML models in production serving different "
            "business functions. Define what to monitor (input distribution, prediction "
            "distribution, latency, error rates), alerting thresholds, and the on-call "
            "response playbook for model-specific incidents."
        ),
        "rubric_dimensions": {
            "problem_framing": "Distinguishes model-level vs system-level monitoring needs",
            "tradeoff_reasoning": "Balances alert sensitivity vs fatigue across 12 models",
            "prod_constraints": "Handles different SLAs per model and cross-model dependencies",
            "verification_plan": "Proposes alert validation method and runbook testing cadence",
        },
    },
]


def create_web_tables(conn: sqlite3.Connection) -> None:
    """Create web-specific tables alongside the existing CLI tables."""
    create_tables(conn)

    conn.executescript("""
        CREATE TABLE IF NOT EXISTS oa_questions (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            difficulty TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            examples TEXT NOT NULL DEFAULT '[]',
            hints TEXT NOT NULL DEFAULT '[]',
            tags TEXT NOT NULL DEFAULT '[]'
        );

        CREATE TABLE IF NOT EXISTS scenarios (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            rubric_dimensions TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS web_sessions (
            id TEXT PRIMARY KEY,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            oa_question_id TEXT REFERENCES oa_questions(id),
            scenario_id TEXT REFERENCES scenarios(id),
            oa_answer TEXT,
            scenario_answer TEXT,
            oa_evaluation TEXT,
            scenario_evaluation TEXT,
            status TEXT NOT NULL DEFAULT 'started'
        );

        CREATE TABLE IF NOT EXISTS action_items (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL REFERENCES web_sessions(id),
            lane TEXT NOT NULL,
            task TEXT NOT NULL,
            done_criteria TEXT NOT NULL,
            estimated_minutes INTEGER,
            artifact_expected TEXT,
            status TEXT NOT NULL DEFAULT 'todo'
        );

        CREATE TABLE IF NOT EXISTS gap_cards (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL REFERENCES web_sessions(id),
            taxonomy_version TEXT NOT NULL DEFAULT 'v1',
            oa_mistakes TEXT NOT NULL DEFAULT '[]',
            scenario_rubric TEXT NOT NULL DEFAULT '{}',
            summary TEXT NOT NULL,
            next_actions TEXT NOT NULL DEFAULT '[]'
        );

        CREATE INDEX IF NOT EXISTS idx_web_sessions_status ON web_sessions(status);
        CREATE INDEX IF NOT EXISTS idx_action_items_session ON action_items(session_id);
        CREATE INDEX IF NOT EXISTS idx_gap_cards_session ON gap_cards(session_id);
    """)
    conn.commit()


def seed_oa_questions(conn: sqlite3.Connection) -> None:
    """Insert OA questions (idempotent)."""
    for q in OA_QUESTIONS:
        conn.execute(
            "INSERT OR IGNORE INTO oa_questions (id, title, difficulty, category, description, examples, hints, tags) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                q["id"],
                q["title"],
                q["difficulty"],
                q["category"],
                q["description"],
                json.dumps(q["examples"]),
                json.dumps(q["hints"]),
                json.dumps(q["tags"]),
            ],
        )
    conn.commit()


def seed_scenarios(conn: sqlite3.Connection) -> None:
    """Insert scenarios (idempotent)."""
    for s in SCENARIOS:
        conn.execute(
            "INSERT OR IGNORE INTO scenarios (id, title, category, description, rubric_dimensions) "
            "VALUES (?, ?, ?, ?, ?)",
            [s["id"], s["title"], s["category"], s["description"], json.dumps(s["rubric_dimensions"])],
        )
    conn.commit()


def init_web_db(conn: sqlite3.Connection) -> None:
    """Full web DB init: create all tables + seed questions and scenarios."""
    create_web_tables(conn)
    seed_concepts(conn)
    seed_oa_questions(conn)
    seed_scenarios(conn)


def get_connection() -> sqlite3.Connection:
    """Get a fresh connection (connection-per-request for web concurrency safety)."""
    DB_DIR.mkdir(exist_ok=True)
    db_path = DB_DIR / "app.db"
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn
