Feature: Car details
  As a buyer
  I want the equipment, battery and warranty of one car
  So that I can judge it before visiting the dealer

  Background:
    Given the Renew site has the saved R5 stock

  Scenario: Details by id, number or URL
    When I ask for car "<ref>"
    Then I get car "VEH_442712437" for 34300 euro with warranty "Renew start 12 maanden"

    Examples:
      | ref |
      | VEH_442712437 |
      | 442712437 |
      | https://nl-be.renew.auto/koop-voertuigen-occasions/details.html?productId=VEH_442712437 |

  Scenario: A sold car is reported as not found
    When I ask for car "VEH_123456789" expecting an error
    Then the error mentions "not found"

  Scenario: A missing page is reported as not found
    Given the site answers "not found: /koop-voertuigen-occasions/details.html"
    When I ask for car "VEH_442712437" expecting an error
    Then the error mentions "probably sold"

  Scenario: Other site errors are passed on
    Given the site answers "HTTP 500 for /x"
    When I ask for car "VEH_442712437" expecting an error
    Then the error mentions "HTTP 500"

  Scenario: Nonsense is refused
    When I ask for car "hello" expecting an error
    Then the error mentions "must be an id"

  Scenario: An unlisted heat pump is hinted from the trim, apart from the evidence
    When I ask for car "VEH_442712437"
    Then the heat pump flag is unknown
    But the car likely has a heat pump according to a Renault source
