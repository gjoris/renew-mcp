Feature: Search Renew used cars
  As someone looking for a used EV near Berlaar
  I want to search the Renew stock with filters and a radius
  So that I only see cars I could go and look at

  Background:
    Given the Renew site has the saved R5 stock

  Scenario: Electric Renaults within 50 km of Berlaar
    When I search with brand "Renault", fuel "elektrisch", postcode "2590" and radius 50 km
    Then the results contain "VEH_442712437" at "GROUP PASHUYSEN AARSCHOT" for 34300 euro
    And every car is within 50 km, nearest first
    And the site was asked for fuel "elektrisch" and brand "Renault"

  Scenario: "R5" is pushed to the site as model "5"
    When I search with model "R5"
    Then the site was asked for model "5"
    And 12 cars are found

  Scenario Outline: A model that covers several site values asks the site for each
    Given the stock also has a "<a>" and a "<b>"
    When I search with model "<query>"
    Then the site was asked for models "<a>" and "<b>"
    And 2 cars are found
    And the site was never asked for all pages without a model

    Examples:
      | a      | b             | query         |
      | Kangoo | Kangoo Z.E.   | Kangoo        |
      | Megane | Megane E-Tech | Megane E-Tech |

  Scenario: A model that is not in the stock reads the pages once and finds nothing
    Given the stock also has a "Scenic E-Tech" and a "Kangoo"
    When I search with model "Twingo"
    Then the site was not asked for a model
    And 0 cars are found

  Scenario: The page limit is shared by all model queries
    Given the stock is copied to 60 cars as "Kangoo" and "Kangoo Z.E."
    And the page limit is 2
    When I search with model "Kangoo"
    Then the result says it was truncated
    And 2 pages were read

  Scenario: A car listed twice across pages is returned once
    Given the stock is copied to 30 cars
    And car 25 repeats car 1
    When I search with fuel "elektrisch"
    Then 29 cars are found from 2 pages

  Scenario: Results without a postcode are sorted by price
    When I search with fuel "elektrisch"
    Then the cars are sorted by price, cheapest first
    And no car has a distance

  Scenario: Stock spread over several pages is read completely
    Given the stock is copied to 60 cars
    When I search with fuel "elektrisch"
    Then 60 cars are found from 3 pages

  Scenario: The search stops at the page limit and says so
    Given the stock is copied to 60 cars
    And the page limit is 2
    When I search with fuel "elektrisch"
    Then the result says it was truncated
    And 48 cars are found from 2 pages

  Scenario: Filters the site ignored are applied locally
    Given the site ignores price and mileage filters
    When I search with price 30000 to 34000 euro, at most 10000 km and year 2025 to 2026
    Then every car costs 30000 to 34000 euro, has at most 10000 km and is from 2025 or 2026

  Scenario: A dealer without coordinates gets the postcode centre
    Given the dealer of "VEH_442712437" has no coordinates
    When I search with postcode "2590" and radius 50 km
    Then "VEH_442712437" is about 19 km away

  Scenario: A dealer with an unknown postcode and no coordinates is left out of a radius search
    Given the dealer of "VEH_442712437" has no coordinates and postcode "9999"
    When I search with postcode "2590" and radius 50 km
    Then "VEH_442712437" is not in the results

  Scenario: A site error becomes a clear tool error
    Given the site answers "HTTP 429 for /x: the site is rate-limiting or blocking"
    When I search with fuel "elektrisch" expecting an error
    Then the error mentions "rate-limiting"

  Scenario Outline: Invalid input is refused before any request
    When I search with <args> expecting an error
    Then the error mentions "<message>"
    And the site was not contacted

    Examples:
      | args                | message          |
      | radius 10 km only   | requires postcode |
      | postcode "0000"     | unknown Belgian   |
      | fuel "steam"        | unknown fuel      |
