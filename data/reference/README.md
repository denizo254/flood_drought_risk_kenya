# Reference tables

`knbs_2019_county_population.csv`: total enumerated population per county, from the
2019 Kenya Population and Housing Census, Volume I (KNBS). The national total is 47,564,296.
County names follow geoBoundaries `shapeName` ("Taita Taveta", "Tharaka").

Used for population exposure instead of WorldPop 2020 (unconstrained) totals. Those are
projected from the 2009 census, whose north-eastern counts were widely disputed as
inflated. WorldPop puts Mandera at about 3.1x and Wajir at about 2.2x their 2019 census
counts. WorldPop is still reported alongside, as `population_worldpop`.
