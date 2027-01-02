Feature: The cublet layer's graph file
  cubletgraph reads each package's checkout (its cublet record, its code,
  its Gherkin rules and pubtest's links) and writes pgraph's graph file and
  kinds file, format 1. Every link is a record's `uses` or a test pubtest
  saw run; nothing is worked out. The file names no instance or host.

  Background:
    Given a scratch directory
    And checkouts of the fixtures "alpha, beta" in "repos"
    And the program under test is "cubletgraph"

  Rule: The files pass pgraph's schemas

    Scenario: Two checkouts become a graph file and a kinds file
      When I run "cubletgraph repos alpha beta"
      Then it succeeds
      And it prints "13 nodes, 8 links from 2 packages"
      And the file "code.graph.json" passes pgraph's graph schema
      And the file "code.kinds.json" passes pgraph's kinds schema

    Scenario: The schema copies are the ones their sums name
      When the schema copies are checked against their sums
      Then the result is empty

  Rule: Packages, cublets, functions and rules nest

    Scenario: A cublet sits in its package, with its module's first paragraph and its code
      When I run "cubletgraph repos alpha beta"
      And I read the node "code:cublet/alpha/change" of "code.graph.json"
      Then the result's "parent" is "code:package/alpha"
      And the result's "summary" is "What changed since a commit."
      And the result's "fields.path" is "src/alpha/change.py"
      And the result's "fields.repo" is "Sustenaut/alpha"
      And the result's "fields.third_party.0" is "pypi:PyYAML"

    Scenario: A package carries its version and whether its tests were linked
      When I run "cubletgraph repos alpha beta --owner Example"
      And I read the node "code:package/beta" of "code.graph.json"
      Then the result's "fields.repo" is "Example/beta"
      And the result's "fields.linked" is "false"
      And the result's "fields.cublets" is "1"

    Scenario: A function no test ran is tagged uncovered; one that ran lists its scenarios
      When I run "cubletgraph repos alpha beta"
      And I read the node "code:function/alpha/change#_rust" of "code.graph.json"
      Then the result's "tags.0" is "uncovered"
      And the result's "fields.tests" is "0"

    Scenario: The scenarios that ran a function, with where they are
      When I run "cubletgraph repos alpha beta"
      And I read the node "code:function/alpha/change#Change.kind" of "code.graph.json"
      Then the result's "parent" is "code:cublet/alpha/change"
      And the result's "fields.line" is "10"
      And the result's "fields.ran_note" is "3 scenarios ran it"
      And the result's "fields.ran_by.1.name" is "A deleted reference"
      And the result's "fields.ran_by.1.file" is "tests/features/change.feature"
      And the result's "fields.ran_by.1.line" is "9"

    Scenario: A rule carries its text, its file and its scenarios
      When I run "cubletgraph repos alpha beta"
      And I read the node "code:rule/alpha/change.base" of "code.graph.json"
      Then the result's "summary" is "The comparison is with the commit HEAD left"
      And the result's "fields.file" is "tests/features/change.feature"
      And the result's "fields.line" is "5"
      And the result's "fields.scenarios.0.name" is "A moved reference"
      And the result's "fields.scenarios.1.line" is "9"
      And the result's "fields.tests" is "2"

    Scenario: A rule or scenario inside a doc string is text, not one of the feature's
      When I run "cubletgraph repos alpha beta"
      And I read the node "code:rule/alpha/change.base" of "code.graph.json"
      Then the result's "fields.scenarios.2.name" is "A feature in a doc string"
      And the result's "fields.scenarios.3.name" is "After the doc string"
      And the result does not include "fields.scenarios.4"

    Scenario: A function in a checkout without test links is not called uncovered
      When I run "cubletgraph repos alpha beta"
      And I read the node "code:function/beta/ids#make" of "code.graph.json"
      Then the result's "tags" is "[]"
      And the result does not include "tests"

  Rule: Links come from the records' uses and programs, and from pubtest's links

    Scenario: A program a cublet starts links to the cublet that the program starts, or stands alone
      When I run "cubletgraph repos alpha beta"
      And I read the node "code:program/git" of "code.graph.json"
      Then the result's "kind" is "program"
      And the result does not include "parent"

    Scenario: A cublet that starts a program nobody named says so
      When I run "cubletgraph repos alpha beta"
      And I read the node "code:cublet/beta/ids" of "code.graph.json"
      Then the result's "tags.0" is "unnamed-programs"

    Scenario: Uses go to cublets, to a package with no record, and to third-party packages
      When I run "cubletgraph repos alpha beta"
      And I read the links of "code.graph.json"
      Then the result is:
        """
        [
          "code:cublet/alpha/change runs code:cublet/beta/ids",
          "code:cublet/alpha/change uses code:cublet/beta/ids",
          "code:cublet/alpha/change uses code:package/PyYAML",
          "code:cublet/alpha/change uses code:package/gamma",
          "code:cublet/alpha/change runs code:program/git",
          "code:cublet/beta/ids uses code:package/gamma",
          "code:cublet/beta/ids uses code:package/pubint",
          "code:rule/alpha/change.base test code:function/alpha/change#Change.kind ×2"
        ]
        """

    Scenario: A third-party package is outside our control; a package without a record is not
      When I run "cubletgraph repos alpha beta"
      And I read the node "code:package/PyYAML" of "code.graph.json"
      Then the result's "kind" is "outside"
      And the result's "tags.0" is "third-party"
      And the result's "fields.ecosystem" is "pypi"

    Scenario: A package of ours that has no record is not outside our control
      When I run "cubletgraph repos alpha beta --own pubint"
      And I read the node "code:package/pubint" of "code.graph.json"
      Then the result's "summary" is "Has no cublet record."
      And the result's "tags" is "[]"

    Scenario: A package one record uses and another lists as third-party is ours, whichever comes first
      When I run "cubletgraph repos beta alpha"
      And I read the node "code:package/gamma" of "code.graph.json"
      Then the result's "summary" is "Has no cublet record."
      And the result's "tags" is "[]"

  Rule: The same checkouts give the same bytes, and a record it can't read is refused

    Scenario: Writing twice gives the same file
      When I run "cubletgraph repos alpha beta --out first.json"
      And I run "cubletgraph repos beta alpha --out second.json"
      Then the files "first.json" and "second.json" are the same

    Scenario: A record of a format it doesn't know is refused
      Given the file "repos/beta/src/beta/cublets.json" changes its format to 4
      When I run "cubletgraph repos alpha beta"
      Then it fails
      And stderr mentions "beta's cublet record is format 4; this cubletgraph reads format 3"

    Scenario: A checkout without a record is refused
      Given the file "repos/beta/src/beta/cublets.json" is removed
      When I run "cubletgraph repos alpha beta"
      Then it fails
      And stderr mentions "beta has no cublet record at src/beta/cublets.json"
