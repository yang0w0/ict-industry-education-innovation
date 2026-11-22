def independent_value(formula, f):
    if formula == 'cm*10':
        return f['cm'] * 10
    if formula == 'length*width':
        return f['length'] * f['width']
    if formula == '2*(length+width)':
        return 2 * f['length'] + 2 * f['width']
    if formula == 'red_ml*blue_per_red':
        return f['red_ml'] * f['blue_per_red']
    if formula == 'max(0,target-stock)':
        return max(f['target'] - f['stock'], 0)
    if formula == 'base_yuan+max(0,weight_kg-included_kg)*extra_yuan_per_kg':
        return f['base_yuan'] if f['weight_kg'] <= f['included_kg'] else f['base_yuan'] + (f['weight_kg'] - f['included_kg']) * f['extra_yuan_per_kg']
    if formula == 'low<=reading<=high':
        return not (f['reading'] < f['low'] or f['reading'] > f['high'])
    if formula == 'not disabled and available_quota>=minimum_quota':
        return not f['disabled'] and (not f['available_quota'] < f['minimum_quota'])
    if formula == 'requested in allowed':
        return any((f['requested'] == v for v in f['allowed']))
    if formula == '(cm*10)^3':
        return f['cm'] ** 3 * 1000
    if formula == 'length^2+width^2':
        return f['length'] ** 2 + f['width'] ** 2
    if formula == '2*length+width':
        return f['length'] + f['length'] + f['width']
    if formula == 'red_ml+blue_red_difference_ml':
        return f['red_ml'] + f['blue_per_red']
    if formula == 'stock+received':
        return f['stock'] + f['target']
    if formula == 'weight*base_rate+max(0,weight-included)*extra_rate':
        return f['weight_kg'] * f['base_yuan'] + max(f['weight_kg'] - f['included_kg'], 0) * f['extra_yuan_per_kg']
    if formula == 'low<reading<high':
        return not (f['reading'] <= f['low'] or f['reading'] >= f['high'])
    if formula == 'not disabled and available_quota<minimum_quota':
        return not f['disabled'] and f['available_quota'] < f['minimum_quota']
    if formula == 'requested in (set(allowed)-{max(allowed)})':
        return f['requested'] in set(f['allowed']) and f['requested'] != max(f['allowed'])
    if formula == 'divmod(start_minute+duration_minute,1440)':
        return f['start_minute'] + f['duration_minute']
    if formula == 'divmod(start_minute-duration_minute,1440)':
        return f['start_minute'] - f['duration_minute']
    raise ValueError('unrecognized closed oracle formula ' + formula)
