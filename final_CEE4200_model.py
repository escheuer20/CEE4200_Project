# -*- coding: utf-8 -*-
"""
Created on Fri Nov  6 20:59:26 2026

@author: hsche
"""
# import necessary functions
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from datetime import datetime

## Imported Inflow Data from Mekong River Commision
ds_mrc = pd.read_csv('mrc_luang_data.csv')

ds_mrc['Timestamp'] = pd.to_datetime(ds_mrc['Timestamp'].str[:10], errors='coerce')
ds_mrc = ds_mrc.groupby("Timestamp", as_index = False)['Value'].mean()
ds_mrc = ds_mrc[26234:]
exact_dates = list(ds_mrc['Timestamp'])
inflow_data = ds_mrc['Value']

timestamps = []
for d in exact_dates:
    day = str(d)
    day = day[:10]
    timestamps.append(day)
dates_for_plot = [datetime.strptime(ts, '%Y-%m-%d') for ts in timestamps]


# select dates
date_start=str(exact_dates[0])
year_start=int(date_start[:4])
date_end=str(exact_dates[-1])
year_end=int(date_end[:4])


# plot inflow plot
days=np.linspace(year_start,year_end,len(inflow_data))
plt.plot(dates_for_plot,inflow_data)
plt.title('Inflow Data over Time')
plt.xlabel('Time (years)')
plt.ylabel('Inflow (m^3/s)')
plt.show()

# plot vertical lines where wet season and dry season occur
plt.figure()
plt.plot(dates_for_plot,inflow_data)
plt.axvline(x=datetime.strptime('2019-11-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2020-05-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2020-11-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2021-05-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2021-11-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2022-05-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2022-11-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2023-05-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2023-11-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2024-05-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2024-11-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2025-05-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2025-11-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2026-05-15','%Y-%m-%d'), c='k')
plt.axvline(x=datetime.strptime('2026-11-15','%Y-%m-%d'), c='k')
plt.title('Inflow Data over Time with Wet/Dry Season Division')
plt.xlabel('Time (years)')
plt.ylabel('Inflow (m^3/s)')

# %% CREATE MODEL OF DAM
# dam parameters
min_level=278 # meters
max_level=298 # meters
storage= 1300000000 # m^3 (changed based on online resources)
turb_capacity = 5000 # m^3/s (changed based on online resources)
flush_capacity = 3980 #m^3/s
area_reservoir = storage/max_level
max_storage = storage
constant_max_storage = storage
min_storage=area_reservoir*min_level
seconds_in_day = 60*60*24
seconds_in_hour = 60*60
max_power = 1289 #MW
design_head = 18.9 #m
operating_level = max_level # m, level the dam tries to hold the reservoir at
tailwater_level = min_level - design_head
live_fraction = .2 #fraction of resevoir where build up will effect head (i.e. not at the very base of the dam)


#sediment parameters, mostly placeholders until we can properly parameterize
sed_load = 100*10**6 # T/year #sourced from a paper (Xun Chua et al 2024)
bulk_density = 1.3 #t/m^3
flushed_goal = 0.4 # fraction of the sediment in the reservoir to flush out each flush season
flush_concentration = 0.02 # t/m^3, sediment carried per m^3 of flushing water (source needed)

#create functions for the various sediment stratagies

def TE(capacity, annual_inflow):
    R = capacity/annual_inflow
    te = R/(0.012+1.02*R)
    return te

def bau(TE, sed_vol):
    #business as usual
    dv = TE*sed_load/bulk_density #accumulated sediment
    return sed_vol + dv

def flushing(TE, sediment_vol):
    # sediment builds up the same as BAU here; the actual flushing happens
    # inside run_dam during the chosen flush season (turbines off while flushing)
    dv = TE*sed_load/bulk_density
    return sediment_vol + dv

#create flush days

# wet flush on Sep 1
wet_index = timestamps.index('2020-09-01')
# dry flush on March 1
dry_index = timestamps.index('2020-03-01')
wet_flush = [[wet_index, wet_index+100]]
dry_flush = [[dry_index, dry_index+100]]
while wet_index<len(timestamps)-364:
    wet_index = wet_index+365
    wet_flush.append([wet_index, wet_index+100])
while dry_index<len(timestamps)-364:
    dry_index = dry_index+365
    dry_flush.append([dry_index, dry_index+100])

def run_dam(ts, flow_data, sed_strat, flush_season, flushed_goal):
    #ts is time_step so we can experiment with appropriate timesteps given dam fills very quickly
    #flush_season is wet or dry, the season flushing happens in
    flow_data = list(flow_data)
    ts_sec = ts * seconds_in_hour # seconds in timestep
    steps_day = int(24/ts) #steps in a day
    steps_year = 365 * steps_day
    steps = len(flow_data)* steps_day

    max_storage = storage
    min_storage = area_reservoir *min_level
    sediment_vol = 0

    # flushing toggle variables
    flushed_yet = False  # set to false at the begining
    vol_flushed = 0      # m^3 of sediment flushed so far this season
    flush_target = 0     # m^3 of sediment to flush this season
    if flush_season == 'wet':
        other_season = 'dry'
        days_flush = wet_flush
        days_no_flush = dry_flush
    else:
        other_season = 'wet'
        days_flush = dry_flush
        days_no_flush = wet_flush

    ##initialize lists
    # reservoir starts at minimum storage
    s_lis = [min_storage] #m^3
    energy_lis = [0] #MW-hour
    tot_discharge_lis=[0] #m^3
    turbine_water_lis=[0] #m^3
    turbine_time_lis=[0] #hour
    spillway_lis=[0] #m^3 includes the water released through the flushing gates
    capacity_lis=[]
    flush_hours_lis = [] #hours spent flushing each year
    sed_vol_flushed = []
    sed_vol_lis = [0]
    last_index = 0
    dilution_perc = []

    for j in range(steps - 1):
        day = (j+1)//steps_day
        # still tackle sediment once per year, but for multiple days
        if j % steps_year ==0:
            annual_inflow = sum(flow_data[day:day+365])*seconds_in_day
            te = TE(storage - sediment_vol, annual_inflow)
            sediment_vol= sed_strat(te, sediment_vol)
            # only part of the sediment fills up in the "live" area
            max_storage = constant_max_storage - sediment_vol*live_fraction
            #if max_storage < min_storage:     # live storage completely full of sediment
                #max_storage = min_storage
            capacity_lis.append((storage - sediment_vol)/(10**6))
            flush_hours_lis.append(0)
        level = s_lis[-1]/area_reservoir
        head = level - tailwater_level
        if head<0:
            head=0
        head_ratio = min(head/design_head, 1)
        target_storage = min(area_reservoir*operating_level, max_storage) # can't hold above what sediment allows

        # add inflow to storage from previous day
        imagined_storage=flow_data[day]*ts_sec+s_lis[-1]

        # decide whether to flush this time step, kinda like the first toggle
        #but ensures you can have multiple flushing days
        flushing_now = False
        if sed_strat == flushing:
            if any(start <= day <= end for start, end in days_flush):
                if flushed_yet == False:
                    if vol_flushed == 0: # start of this season's flush, set the goal
                        flush_target = flushed_goal*sediment_vol #flush goal is a percentage, this gives the actual amount of sediment
                    if vol_flushed < flush_target:
                        flushing_now = True #second toggle remains true to keep flushing
                    else:
                        flushed_yet = True # first toggle on so there'sno more flushing this season
            else:
                # opposite season has arrived, so toggle turns on so we can flush again next flush season 
                vol_flushed = 0
                flushed_yet = False
        # model the flushing
        if flushing_now:
            # flushing gates open: all water above min level leaves through them
            flush_water = ts_sec*flush_capacity
            if flush_water < 0:
                flush_water = 0
            spill=0
            if flush_water < imagined_storage-target_storage:
                spill = imagined_storage-target_storage-flush_water
            elif flush_water > imagined_storage-target_storage:
                flush_water = imagined_storage-target_storage
            flushed = flush_concentration*flush_water/bulk_density # m^3 of sediment carried out
            if flushed > sediment_vol: # can't flush more than is there
                flushed = sediment_vol
            sed_vol_flushed.append(flushed)
            dilution=flushed/flush_water
            dilution_perc.append(dilution)
            sediment_vol = sediment_vol - flushed
            if sediment_vol<0:
                sediment_vol=0
            vol_flushed = vol_flushed + flushed
            flush_hours_lis[-1] = flush_hours_lis[-1] + ts
            # less sediment means more live storage again
            max_storage = constant_max_storage - sediment_vol*live_fraction
            if max_storage < min_storage:
                max_storage = min_storage
            energy_lis.append(0)
            turbine_water_lis.append(0)
            turbine_time_lis.append(0)
            spillway_lis.append(flush_water) #all of the flushed water goes to the spillway
            tot_discharge=flush_water+spill
            tot_discharge_lis.append(tot_discharge)
        elif imagined_storage>target_storage:
            #can release water through turbines to get power
            sed_vol_flushed.append(0)
            poss_turb_vol = imagined_storage-target_storage #possible volume through turbines
            poss_turb_sec = poss_turb_vol/turb_capacity #possible run time of turbines
            if poss_turb_sec>=ts_sec:
                #turbine runs the whole day, any remaining water must be lost through spillways
                turb_time = ts_sec
                turbine_time_lis.append(ts_sec/seconds_in_hour)
                turb_water=turb_time*turb_capacity
                turbine_water_lis.append(turb_water)
                remaining_water=imagined_storage-turb_water
                if remaining_water>max_storage: #must release water through spillway
                    spill=remaining_water-max_storage
                else: #water level is below maximum line after turbines run, no need for spill
                    spill=0
                spillway_lis.append(spill)
                #calculate energy
                energy=max_power*turb_time/seconds_in_hour*head_ratio
            else: # turbine runs less than full day and no need to lose water through spillways
                spill=0
                spillway_lis.append(spill)
                turb_time=poss_turb_sec # as calculated above
                turbine_time_lis.append(turb_time/seconds_in_hour)
                turb_water=poss_turb_vol
                turbine_water_lis.append(turb_water)
                # calculate energy
                energy=max_power*turb_time/seconds_in_hour*head_ratio
            energy_lis.append(energy)
            tot_discharge=spill+turb_water
            tot_discharge_lis.append(tot_discharge)
        else: # imagined_storage<=target_storage
            sed_vol_flushed.append(0)
            energy = 0
            energy_lis.append(energy)
            tot_discharge=0
            tot_discharge_lis.append(tot_discharge)
            turbine_water_lis.append(0)
            turbine_time_lis.append(0)
            spillway_lis.append(0)

        new_storage = imagined_storage-tot_discharge
        if new_storage>constant_max_storage:
            print('Something is wrong! New storage cannot exceed maximum storage')
        s_lis.append(new_storage)
        sed_vol_lis.append(sediment_vol)

    #sum each year's energy
    annual_energy_lis = []
    for y in range(len(capacity_lis)):
        start = 1 + y*steps_year
        y_energy = sum(energy_lis[start: start+steps_year])
        annual_energy_lis.append(y_energy)

    #combine everything into a dictionary for efficiency purposes
    results = {'storage': s_lis,                   #per ts
               'energy': energy_lis,               #per ts
               'discharge': tot_discharge_lis,     #per ts
               'turbine_water': turbine_water_lis, #per ts
               'turbine_time': turbine_time_lis,   #per ts
               'spillway': spillway_lis,           #per ts
               'sed_flushed' : sed_vol_flushed,    #per ts
               'sed_volume' : sed_vol_lis,         #per ts
               'dilution' : dilution_perc,
               'capacity': capacity_lis,           #per yr
               'annual_energy': annual_energy_lis, #per yr
               'flush_hours': flush_hours_lis}     #per yr
    return results
# %% Plot Reservoir Capacity & Energy Production from 2020 -> 2026

time_step = 1
strategies = [bau, flushing, flushing]
names = ['BAU', 'Flushing (wet season)', 'Flushing (dry season)']
flush_seasons = ['wet', 'wet', 'dry'] # only matters for the flushing runs

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 10), sharex=True)
for i in range(len(strategies)):
    results = run_dam(time_step, inflow_data, strategies[i], flush_seasons[i], flushed_goal)
    years = np.arange(len(results['capacity'])) + year_start + 1

    ax1.plot(years, results['capacity'], label=names[i])
    ax2.plot(years, np.array(results['annual_energy'])/1000, label=names[i])  # GWh 

    print(names[i])
    print('  final capacity:', round(results['capacity'][-1]), 'Mm^3')
    print('  total energy:  ', round(sum(results['annual_energy'])/1000), 'GWh')
    print('  avg ann energy ', round(np.mean(results['annual_energy'])/1000,1), 'GWh')
    print('  avg flush time ', round(np.mean(results['flush_hours'])/24,1), 'days/yr')
    print('  max flush time ', round(np.max(results['flush_hours'])/24,1), 'days/yr')
    
    

ax1.set_ylabel('Capacity (Mm$^3$)')
ax1.set_title('Reservoir Capacity')
ax1.legend()
ax2.set_ylabel('Energy (GWh/yr)')
ax2.set_title('Energy Production')
ax2.set_xlabel('Year')
plt.show()

# %% Plot impact of sediment removal percentage on removal days and annual energy production
max_dry_days = []
max_wet_days = []
max_days_season = [0, max_wet_days, max_dry_days]
avg_dry_days = []
avg_wet_days = []
avg_days_season = [0, avg_wet_days, avg_dry_days]
min_dry_days = []
min_wet_days = []
min_days_season = [0, min_wet_days, min_dry_days]

#looking at average, minimum, and maximum days of flushing at different percentages for wet and dry season
percent_removed = np.linspace(0,0.9,20)
fig2, (axis1, axis2, axis3) = plt.subplots(3,1, figsize=(10,10))
for p in percent_removed:
    flushed_goal = p
    for i in range(1, len(strategies)):
        results = run_dam(time_step, inflow_data, strategies[i], flush_seasons[i], flushed_goal)
        hours_flush = results['flush_hours']
        if sum(hours_flush) != 0:
            hours_flush = [x for x in hours_flush if x!=0]
        max_days_season[i].append(np.max(results['flush_hours'])/24)
        avg_days_season[i].append(np.mean(results['flush_hours'])/24)
        min_days_season[i].append(np.min(hours_flush)/24)

for i in range(1, len(strategies)):
    axis1.scatter(percent_removed, max_days_season[i], label=names[i])
    axis2.scatter(percent_removed, avg_days_season[i], label=names[i])
    axis3.scatter(percent_removed, min_days_season[i], label=names[i])

axis1.set_ylabel('Maximum Flush Time (days)')
axis1.set_title('Maximum Days Spent Flushing')
axis1.legend()
axis2.set_ylabel('Average Flush Time (days)')
axis2.set_title('Average Days Spent Flushing')
axis3.set_ylabel('Minimum Flush Time (days)')
axis3.set_title('Minimum Days Spent Flushing')
axis3.set_xlabel('Percent of Total Sediment Removed')
plt.tight_layout()
plt.show()


# looking at energy production for different percentages over dry and wet season
dry_avg_energy = []
wet_avg_energy = []
avg_energy_season = [0, wet_avg_energy, dry_avg_energy]
percent_removed = np.linspace(0,0.9,20)
percent_removed = percent_removed[1:]
fig2, (axis1) = plt.subplots(1,1, figsize=(10,10))
for p in percent_removed:
    flushed_goal = p
    for i in range(1, len(strategies)):
        results = run_dam(time_step, inflow_data, strategies[i], flush_seasons[i], flushed_goal)
        avg_energy_season[i].append(np.mean(results['annual_energy']))
for i in range(1, len(strategies)):
    axis1.scatter(percent_removed, avg_energy_season[i], label=names[i])
axis1.legend()
axis1.set_ylabel('Energy (GWh/yr)')
axis1.set_title('Annual Energy Production')
axis1.set_xlabel('Percent ot Total Sediment Removed')
plt.tight_layout()
plt.show()
# %% Plotting sediment release and power production
 
# plotting sediment release
flushed_goal = 0.4
plt.figure()
for i in range(1, len(strategies)):
    steps=np.linspace(dates_for_plot[0],dates_for_plot[-1],len(inflow_data)*24)
    r = run_dam(time_step, inflow_data, strategies[i], flush_seasons[i], flushed_goal)
    print(r['flush_hours'])
    steps=steps[1:]
    sed=r['sed_flushed']
    sed = sed
    plt.plot(steps, sed, label=names[i])
plt.xlabel('Years')
locs, labels = plt.xticks()
plt.xticks(locs[::5])
plt.ylabel('Volume of Flushed Sediment (m^3)')
plt.legend()
plt.title(f'Flushed Sediment {flushed_goal*100}% Removal')
plt.show()

#plotting power production
plt.figure()
for i in range(1, len(strategies)):
    steps=np.linspace(dates_for_plot[0],dates_for_plot[-1],len(inflow_data)*24)
    r = run_dam(time_step, inflow_data, strategies[i], flush_seasons[i], flushed_goal)
    steps=steps
    energy=r['energy']
    print(r['annual_energy'])
    energy=energy
    plt.plot(steps, energy, label=names[i])
plt.xlabel('Years')
locs, labels = plt.xticks()
plt.xticks(locs[::5])
plt.ylabel('Energy (GWh/yr)')
plt.legend()
plt.title(f'Power Production {flushed_goal*100}% Removal')
plt.show()
# %% Plot how sediment volume changes
# sediment volume 
plt.figure()
percent_removed = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
for i in range(1, len(strategies)-1):
    for p in percent_removed:
        flushed_goal=p
        results = run_dam(time_step, inflow_data, strategies[i], flush_seasons[i], flushed_goal)
        #years = np.arange(len(results['capacity'])) + year_start
        steps=np.linspace(dates_for_plot[0],dates_for_plot[-1],len(inflow_data)*24)
        sed = results['sed_volume']
        plt.plot(steps, sed, label=f'{p*100}%')
        
plt.xlabel('Years')
plt.ylabel('Stored Sediment (m^3)')
plt.legend()
plt.title('Sediment Volume over Time')
plt.show()
# %% create Parallel Coordinates Plot based on singular inflow data
# first start by comparing Avg Days, Dilution, Energy, and Sediment Flushed
import pandas as pd 
from pandas.plotting import parallel_coordinates
import matplotlib.cm as cm
from matplotlib.lines import Line2D

percent_removed = list(np.linspace(0.1,0.9,9))
sed_volume = []
avg_days_flush = []
energy = []
sed_flushed = []
perc_diluted = []

for i in range(1, len(strategies)):
    for p in percent_removed:
        flushed_goal=p
        results = run_dam(time_step, inflow_data, strategies[i], flush_seasons[i], flushed_goal)
        avg_days_flush.append(np.mean(results['flush_hours'])/24)
        sed_volume.append(np.mean(results['sed_volume']))
        energy.append(np.mean(results['annual_energy']))
        sed_flushed.append(np.mean(results['sed_flushed']))
        perc_diluted.append(np.mean(results['dilution']))
neg_dilution = [-x for x in perc_diluted]
neg_avg_days_flush=[-x for x in avg_days_flush]
seasons = []
for i in range(len(percent_removed)):
    seasons.append('Wet')
for i in range(len(percent_removed)):
    seasons.append('Dry')

percents = percent_removed + percent_removed
df = pd.DataFrame({
    'Season' : seasons,
    'Percent' : percents,
    'Avg. Days (Neg.)' : neg_avg_days_flush,
    'Dilution (Neg.)' : neg_dilution,
    'Sediment Flushed' : sed_flushed,
    'Energy' : energy
    })
#scale
metrics = ['Avg. Days (Neg.)', 'Dilution (Neg.)', 'Energy', 'Sediment Flushed']
df_scaled = df.copy()
df_scaled[metrics] = (df[metrics]-df[metrics].min())/(df[metrics].max()-df[metrics].min())
df_scaled['Label'] = (
    df_scaled['Season'] + ' ' + df_scaled['Percent'].astype(str) + '%'
)
print(df_scaled)
best = 0
for i in range(len(df_scaled['Energy'])):
    energy = df_scaled['Energy']
    days = df_scaled['Avg. Days (Neg.)']
    dil = df_scaled['Dilution (Neg.)']
    sed = df_scaled['Sediment Flushed']
    label = df_scaled['Label']
    maybe = energy[i]+days[i]+dil[i]+sed[i]
    maybe = maybe/4
    print(label[i], maybe)
    
 #figure out colors
wet_shades = cm.Blues(np.linspace(0.3,1.0, len(percent_removed)))
dry_shades = cm.Reds(np.linspace(0.3,1.0, len(percent_removed)))
colors = list(wet_shades) + list(dry_shades)
# plot
plt.figure(figsize=(8,5))
parallel_coordinates(
    frame=df_scaled,
    class_column='Label',
    cols=metrics,
    color = colors,
    linewidth = 2,
    alpha = 0.8
    )

legend_handles = [
    Line2D([0], [0], color=cm.Blues(0.75), lw=2.5, label='Wet (10% → 90%)'),
    Line2D([0], [0], color=cm.Reds(0.75), lw=2.5, label='Dry (10% → 90%)'),
]
plt.legend(handles=legend_handles, title='Season', loc='lower left')

plt.title('Wet vs. Dry Season at Varying Removal Percentages')
plt.ylabel('Normalized Value (0=Min, 1=Max')
plt.grid(True, alpha=0.3)
plt.show()

# create parallel plot comparing maximum and average days
max_days_flush = []
avg_days_flush = []

for i in range(1, len(strategies)):
    for p in percent_removed:
        flushed_goal=p
        results = run_dam(time_step, inflow_data, strategies[i], flush_seasons[i], flushed_goal)
        hours_flush=results['flush_hours']
        if sum(hours_flush) != 0:
            hours_flush = [x for x in hours_flush if x!=0]
        max_days_flush.append(np.max(hours_flush)/24)
        avg_days_flush.append(np.mean(hours_flush)/24)

seasons = []
for i in range(len(percent_removed)):
    seasons.append('Wet')
for i in range(len(percent_removed)):
    seasons.append('Dry')

percents = percent_removed + percent_removed
df = pd.DataFrame({
    'Season' : seasons,
    'Percent' : percents,
    'Maximum Days' : max_days_flush,
    'Average Days' : avg_days_flush,
    })
#scale
metrics = ['Maximum Days', 'Average Days']
df['Label'] = (
    df['Season'] + ' ' + df['Percent'].astype(str) + '%'
)
 #figure out colors
wet_shades = cm.Blues(np.linspace(0.3,1.0, len(percent_removed)))
dry_shades = cm.Reds(np.linspace(0.3,1.0, len(percent_removed)))
colors = list(wet_shades) + list(dry_shades)
# plot
plt.figure(figsize=(8,5))
parallel_coordinates(
    frame=df,
    class_column='Label',
    cols=metrics,
    color = colors,
    linewidth = 2,
    alpha = 0.8
    )

legend_handles = [
    Line2D([0], [0], color=cm.Blues(0.75), lw=2.5, label='Wet (10% → 90%)'),
    Line2D([0], [0], color=cm.Reds(0.75), lw=2.5, label='Dry (10% → 90%)'),
]
plt.legend(handles=legend_handles, title='Season', loc='best')

plt.title('Wet vs. Dry Season based on Sediment Reduction')
plt.ylabel('Days to Remove Sediment')
plt.grid(True, alpha=0.3)
plt.show()

# %% Genetic Algorithm
# create genetic algorithm for one inflow
from pymoo.algorithms.moo.nsga2 import NSGA2
from pymoo.core.problem import ElementwiseProblem
from pymoo.optimize import minimize

class XayaburiOptimization(ElementwiseProblem):
    def __init__(self, season='wet'):
        self.season = season
        super().__init__(
            n_var=1,
            n_obj=4,
            n_ieq_constr = 1,
            xl=np.array([15.0]),
            xu=np.array([85.0]),
        )
    def _evaluate(self, x, out, *args, **kwargs):
        removal_pct = x[0]
        
        r = run_dam(ts=1, flow_data=inflow_data, 
                    sed_strat=flushing, 
                    flush_season=self.season, 
                    flushed_goal=removal_pct/100)
        avg_days = np.mean(r['flush_hours'])/24
        tot_energy = np.sum(r['annual_energy'])/1000 #GWh
        sed_flushed = np.sum(r['sed_flushed'])
        dilution = np.mean(r['dilution']) # %
        
        # pymoo minimizes so we need to multiply maximums by -1
        f1 = avg_days
        f2 = -tot_energy
        f3 = -sed_flushed
        f4 = dilution
        out['F'] = [f1,f2,f3,f4]
        
        # add constraints
        out['G'] = [avg_days - 20]

def optimize_season(season_name):
    problem = XayaburiOptimization(season=season_name)
    algorithm = NSGA2(pop_size=100)
    res = minimize(
        problem,
        algorithm,
        ('n_gen', 20),
        seed=42,
        verbose=True,
        save_history=True,
        )
    return res

res_wet = optimize_season('wet')
X=res_wet.X
F=res_wet.F
opt_percentages = X[:, 0]
opt_days = F[:, 0]
opt_energy = - F[:, 1]
opt_flush = - F[:, 2]
opt_dilution = F[:, 3]

res_dry = optimize_season('dry')
X=res_dry.X
F=res_dry.F
opt_percentages2 = X[:, 0]
opt_days2 = F[:, 0]
opt_energy2 = - F[:, 1]
opt_flush2 = - F[:, 2]
opt_dilution2 = F[:, 3]


# %% create plots
plt.figure()
sc = plt.scatter(opt_percentages, opt_energy, c=opt_days, cmap="viridis")
plt.plot(max(opt_percentages),max(opt_energy),c='#440154' ,marker='*', label='Ideal')
plt.plot(min(opt_percentages),min(opt_energy),c='#FDE725',marker='s', label='Nadir')
plt.legend()
plt.colorbar(sc, label="Days")
plt.xlabel("Sediment Removal (%)")
plt.ylabel("Energy Generation (GWh)")
plt.title("Wet Season Pareto Front")
plt.show()

plt.figure()
sc = plt.scatter(opt_percentages2, opt_energy2, c=opt_days2, cmap="viridis")
plt.plot(max(opt_percentages2),max(opt_energy2),c='#440154' ,marker='*', label='Ideal')
plt.plot(min(opt_percentages2),min(opt_energy2),c='#FDE725',marker='s', label='Nadir')
plt.legend()
plt.colorbar(sc, label="Days")
plt.xlabel("Sediment Removal (%)")
plt.ylabel("Energy Generation (GWh)")
plt.title("Dry Season Pareto Front")
plt.show() 

plt.figure()
sc = plt.scatter(opt_days, opt_flush, c=opt_percentages, cmap="viridis")
plt.scatter(opt_days2, opt_flush2, c=opt_percentages2, cmap="magma")
plt.colorbar(sc, label="Sediment Removal (%)")
plt.plot(min(opt_days),max(opt_flush),c='#440154' ,marker='*', label='Ideal')
plt.plot(max(opt_days2),min(opt_flush),c='#FDE725',marker='s', label='Nadir')
plt.legend()
plt.xlabel("Average Days")
plt.ylabel("Sediment Flushed (m^3)")
plt.title("Pareto Fronts: Avg. Days & Flushed Sediment")
plt.show()

plt.figure()
sc = plt.scatter(opt_percentages, opt_energy, c=opt_days, cmap="viridis")
plt.scatter(opt_percentages2, opt_energy2, c=opt_days2, cmap="magma")
plt.plot(max(opt_percentages2),max(opt_energy2),c='#440154' ,marker='*', label='Ideal')
plt.plot(min(opt_percentages2),min(opt_energy),c='#FDE725',marker='s', label='Nadir')
plt.legend()
plt.colorbar(sc, label="Days")
plt.xlabel("Sediment Removal (%)")
plt.ylabel("Energy Generation (GWh)")
plt.title("Pareto Fronts: Percent Removal & Total Energy")
plt.show()

# %% Parallel Coordinates Plot based on optimal solutions from Genetic Algorithm
import pandas as pd 
from pandas.plotting import parallel_coordinates
import matplotlib.cm as cm
from matplotlib.lines import Line2D


df_wet = pd.DataFrame({
    'Season' : 'wet',
    'Percent' : opt_percentages,
    'Avg. Days (Neg.)' : opt_days*-1,
    'Dilution (Neg.)' : opt_dilution*-1,
    'Sediment Flushed' : opt_flush,
    'Energy' : opt_energy
    })
df_dry = pd.DataFrame({
    'Season' : 'dry',
    'Percent' : opt_percentages2,
    'Avg. Days (Neg.)' : opt_days2*-1,
    'Dilution (Neg.)' : opt_dilution2*-1,
    'Sediment Flushed' : opt_flush2,
    'Energy' : opt_energy2
    })
df=pd.concat([df_wet, df_dry], ignore_index=True)
#scale
metrics = ['Avg. Days (Neg.)', 'Dilution (Neg.)', 'Energy', 'Sediment Flushed']
df_scaled = df.copy()
df_scaled[metrics] = (df[metrics]-df[metrics].min())/(df[metrics].max()-df[metrics].min())
df_scaled['Label'] = (
    df_scaled['Season'] + ' ' + df_scaled['Percent'].astype(str) + '%'
)
    
 #figure out colors
wet_shades = cm.Blues(opt_percentages/100)
dry_shades = cm.Reds(opt_percentages2/100)
colors = list(wet_shades) + list(dry_shades)
# plot
plt.figure(figsize=(8,5))
parallel_coordinates(
    frame=df_scaled,
    class_column='Label',
    cols=metrics,
    color = colors
    )

legend_handles = [
    Line2D([0], [0], color=cm.Blues(0.75), lw=2.5, label='Wet (15% → 85%)'),
    Line2D([0], [0], color=cm.Reds(0.75), lw=2.5, label='Dry (15% → 85%)'),
]
plt.legend(handles=legend_handles, title='Wet', loc='lower left')

plt.title('Wet vs. Dry Season at Pareto Optimal Removal Percentages (Given Inflow)')
plt.ylabel('Normalized Value (0=Min, 1=Max)')
plt.show()

# %% Assign weights to find singular solution
opt_lists_wet = [opt_days, opt_energy, opt_flush, opt_dilution]
opt_lists_dry = [opt_days2, opt_energy2, opt_flush2, opt_dilution2]
norm_lis_wet = []
norm_lis_dry = []
for i in range(len(opt_lists_wet)):
    wet_list = opt_lists_wet[i]
    maxi = max(wet_list)
    mini = min(wet_list)
    if maxi==mini:
        print(i)
    wet_normal = [(x - mini)/(maxi-mini) for x in wet_list]
    norm_lis_wet.append(wet_normal)
    dry_list = opt_lists_dry[i]
    maxi = max(dry_list)
    mini = min(dry_list)
    diff = maxi-mini
    if maxi == mini:
        diff=1
    dry_normal = [(x - mini)/diff for x in dry_list]
    norm_lis_dry.append(dry_normal)
cumulative_wet_vals = []
cumulative_dry_vals = []
for j in range(len(opt_days)):
    days = norm_lis_wet[0]
    energy = norm_lis_wet[1]
    flush = norm_lis_wet[2]
    dilute = norm_lis_wet[3]
    cumulative_wet_vals.append(-0.25*days[j]+0.25*energy[j]+0.25*flush[j]-0.25*dilute[j])
    days2 = norm_lis_dry[0]
    energy2 = norm_lis_dry[1]
    flush2 = norm_lis_dry[2]
    dilute2 = norm_lis_dry[3]
    cumulative_dry_vals.append(-0.25*days2[j]+0.25*energy2[j]+0.25*flush2[j]-0.25*dilute2[j])
best_wet_score = max(cumulative_wet_vals)
best_wet_index = cumulative_wet_vals.index(best_wet_score)
best_dry_score = max(cumulative_dry_vals)
best_dry_index = cumulative_dry_vals.index(best_dry_score)
print('Optimal Solution: Equal Weights for Given Inflow')
print(f'Best score for wet season: {round(best_wet_score,2)}')
print(f'Percent Removal: {round(opt_percentages[best_wet_index],2)}')
print(f'Avg Days: {round(opt_days[best_wet_index],1)} Days')
print(f'Total Energy: {round(opt_energy[best_wet_index],2)} GWh')
print(f'Sediment Flush: {round(opt_flush[best_wet_index]/1000,2)} Mm^3')
print(f'Dilution: {round(opt_dilution[best_wet_index]*100,2)} %')
print('')
print(f'Best score for dry season: {round(best_dry_score,2)}')
print(f'Percent Removal: {round(opt_percentages[best_dry_index],2)}')
print(f'Avg Days: {round(opt_days[best_dry_index],1)} Days')
print(f'Total Energy: {round(opt_energy[best_dry_index],2)} GWh')
print(f'Sediment Flush: {round(opt_flush[best_dry_index]/1000,2)} Mm^3')
print(f'Dilution: {round(opt_dilution[best_dry_index]*100,2)} %')

# %% Monte Carlo: create synthetic outflow scenarios
wet = []
dry = []
dates = [datetime(2019,11,15),datetime(2020,5,15),datetime(2020,11,15),
         datetime(2021,5,15),datetime(2021,11,15),datetime(2022,5,15),datetime(2022,11,15),
         datetime(2023,5,15),datetime(2023,11,15),datetime(2024,5,15),datetime(2024,11,15),
         datetime(2025,5,15),datetime(2025,11,15),datetime(2026,5,15),datetime(2026,10,22)]
for n in range(len(dates)-1):
    first_day = dates[n]
    last_day = dates[n+1]
    start = dates_for_plot.index(first_day)
    end = dates_for_plot.index(last_day)
    flow = inflow_data[start:end]
    if n%2==0: #this is a dry season
        dry.append(flow)
    else: #wet season
        wet.append(flow)
    
    
# create synthetic inflow    
import random
synthetic_inflow_lis = []
for n in range(100):
    synthetic_inflow = []
    for y in range(10):
        random_yr = random.randint(0,5)
        random_wetmultiplier = random.uniform(0.6,1.4)
        random_drymultiplier = random.uniform(0.6,1.4)
        dry_season = dry[random_yr]*random_drymultiplier
        dry_season = dry_season.tolist()
        wet_season = wet[random_yr]*random_wetmultiplier
        wet_season = wet_season.tolist()
        #create flow profile for 1 year, dry season then wet season
        new_year = dry_season + wet_season
        if y>0:
            synthetic_inflow = synthetic_inflow + new_year
        else:
            synthetic_inflow = new_year
    synthetic_inflow_lis.append(synthetic_inflow)

#create long term analysis
flow_bank = synthetic_inflow_lis[40:50]
# %% use genetic algorithm to explore synthetic inflows

class XayaburiOptimization(ElementwiseProblem):
    def __init__(self, flow_bank, season='wet'):
        self.flow_bank = flow_bank
        self.season = season
        super().__init__(
            n_var=1,
            n_obj=4,
            n_ieq_constr = 1,
            xl=np.array([15.0]),
            xu=np.array([85.0]),
        )
    def _evaluate(self, x, out, *args, **kwargs):
        removal_pct = x[0]
        
        days_lis, energy_lis, flush_lis, dilution_lis = [], [], [], []
        
        for flow_data in self.flow_bank:
            r = run_dam(ts=1, flow_data=flow_data, 
                        sed_strat=flushing, 
                        flush_season=self.season, 
                        flushed_goal=removal_pct/100)
            days_lis.append(np.mean(r['flush_hours'])/24)
            energy_lis.append(np.sum(r['annual_energy'])/1000) #GWh
            flush_lis.append(np.sum(r['sed_flushed']))
            dilution_lis.append(np.mean(r['dilution'])) # %
        avg_days = np.mean(days_lis)
        tot_energy = np.mean(energy_lis)
        sed_flushed = np.mean(flush_lis)
        dilution = np.mean(dilution_lis)
        
        # pymoo minimizes so we need to multiply maximums by -1
        f1 = avg_days
        f2 = -tot_energy
        f3 = -sed_flushed
        f4 = dilution
        out['F'] = [f1,f2,f3,f4]
        
        # add constraints
        out['G'] = [avg_days - 20]

def optimize_season(season_name):
    problem = XayaburiOptimization(season=season_name, flow_bank=flow_bank)
    algorithm = NSGA2(pop_size=40)
    res = minimize(
        problem,
        algorithm,
        ('n_gen', 20),
        seed=42,
        verbose=True,
        save_history=True,
        )
    return res
res_wet = optimize_season('wet')
X=res_wet.X
F=res_wet.F
opt_percentages = X[:, 0]
opt_days = F[:, 0]
opt_energy = - F[:, 1]
opt_flush = - F[:, 2]
opt_dilution = F[:, 3]

#optimize for dry season
res_dry = optimize_season('dry')
X=res_dry.X
F=res_dry.F
opt_percentages2 = X[:, 0]
opt_days2 = F[:, 0]
opt_energy2 = - F[:, 1]
opt_flush2 = - F[:, 2]
opt_dilution2 = F[:, 3]
# %% CREATE PARALLEL COORDINATES PLOT
df_wet = pd.DataFrame({
    'Season' : 'wet',
    'Percent' : opt_percentages,
    'Avg. Days (Neg.)' : opt_days*-1,
    'Dilution (Neg.)' : opt_dilution*-1,
    'Sediment Flushed' : opt_flush,
    'Energy' : opt_energy
    })
df_dry = pd.DataFrame({
    'Season' : 'dry',
    'Percent' : opt_percentages2,
    'Avg. Days (Neg.)' : opt_days2*-1,
    'Dilution (Neg.)' : opt_dilution2*-1,
    'Sediment Flushed' : opt_flush2,
    'Energy' : opt_energy2
    })
df=pd.concat([df_wet, df_dry], ignore_index=True)
#scale
metrics = ['Avg. Days (Neg.)', 'Dilution (Neg.)', 'Energy', 'Sediment Flushed']
df_scaled = df.copy()
df_scaled[metrics] = (df[metrics]-df[metrics].min())/(df[metrics].max()-df[metrics].min())
df_scaled['Label'] = (
    df_scaled['Season'] + ' ' + df_scaled['Percent'].astype(str) + '%'
)
    
 #figure out colors
wet_shades = cm.Blues(opt_percentages/100)
dry_shades = cm.Reds(opt_percentages2/100)
colors = list(wet_shades) + list(dry_shades)
# plot
plt.figure(figsize=(8,5))
parallel_coordinates(
    frame=df_scaled,
    class_column='Label',
    cols=metrics,
    color = colors
    )

legend_handles = [
    Line2D([0], [0], color=cm.Blues(0.75), lw=2.5, label='Wet (15% → 85%)'),
    Line2D([0], [0], color=cm.Reds(0.75), lw=2.5, label='Dry (15% → 85%)'),
]
plt.legend(handles=legend_handles, title='Wet', loc='lower left')

plt.title('Wet vs. Dry Season at Pareto Optimal Removal Percentages (Synthetic Inflow)')
plt.ylabel('Normalized Value (0=Min, 1=Max)')
plt.show()
    
# %% Assign weights to find optimal solution
# find optimal solutions for dry and wet season
# start by normalizing each list
opt_lists_wet = [opt_days, opt_energy, opt_flush, opt_dilution]
opt_lists_dry = [opt_days2, opt_energy2, opt_flush2, opt_dilution2]
norm_lis_wet = []
norm_lis_dry = []
for i in range(len(opt_lists_wet)):
    wet_list = opt_lists_wet[i]
    maxi = max(wet_list)
    mini = min(wet_list)
    if maxi==mini:
        print(i)
    wet_normal = [(x - mini)/(maxi-mini) for x in wet_list]
    norm_lis_wet.append(wet_normal)
    dry_list = opt_lists_dry[i]
    maxi = max(dry_list)
    mini = min(dry_list)
    diff = maxi-mini
    if maxi == mini:
        diff=1
    dry_normal = [(x - mini)/diff for x in dry_list]
    norm_lis_dry.append(dry_normal)
cumulative_wet_vals = []
cumulative_dry_vals = []
for j in range(len(opt_days)):
    days = norm_lis_wet[0]
    energy = norm_lis_wet[1]
    flush = norm_lis_wet[2]
    dilute = norm_lis_wet[3]
    cumulative_wet_vals.append(-0.25*days[j]+0.25*energy[j]+0.25*flush[j]-0.25*dilute[j])
    days2 = norm_lis_dry[0]
    energy2 = norm_lis_dry[1]
    flush2 = norm_lis_dry[2]
    dilute2 = norm_lis_dry[3]
    cumulative_dry_vals.append(-0.25*days2[j]+0.25*energy2[j]+0.25*flush2[j]-0.25*dilute2[j])
best_wet_score = max(cumulative_wet_vals)
best_wet_index = cumulative_wet_vals.index(best_wet_score)
best_dry_score = max(cumulative_dry_vals)
best_dry_index = cumulative_dry_vals.index(best_dry_score)
print('Optimal Solution: Equal Weights for Synthetic Inflows')
print(f'Best score for wet season: {round(best_wet_score,2)}')
print(f'Percent Removal: {round(opt_percentages[best_wet_index],2)}')
print(f'Avg Days: {round(opt_days[best_wet_index],1)} Days')
print(f'Total Energy: {round(opt_energy[best_wet_index],2)} GWh')
print(f'Sediment Flush: {round(opt_flush[best_wet_index]/1000,2)} Mm^3')
print(f'Dilution: {round(opt_dilution[best_wet_index]*100,2)} %')
print('')
print(f'Best score for dry season: {round(best_dry_score,2)}')
print(f'Percent Removal: {round(opt_percentages[best_dry_index],2)}')
print(f'Avg Days: {round(opt_days[best_dry_index],1)} Days')
print(f'Total Energy: {round(opt_energy[best_dry_index],2)} GWh')
print(f'Sediment Flush: {round(opt_flush[best_dry_index]/1000,2)} Mm^3')
print(f'Dilution: {round(opt_dilution[best_dry_index]*100,2)} %')
    
    






    