import numpy as np

def create_linear_pattern(start=0, end=100, step=10):
    """
    Create a linear pattern from start to end with a specified step.
    
    :param start: Starting value of the pattern.
    :param end: Ending value of the pattern.
    :param step: Step size for the pattern.
    :return: A numpy array containing the linear pattern.
    """
    return np.arange(start, end + step, step)

def create_grid_pattern(x_start=0, x_end=100, x_step=10, y_start=0, y_end=100, y_step=10):
    """
    Create a grid pattern with specified ranges and steps for x and y axes.
    
    :param x_start: Starting value for the x-axis.
    :param x_end: Ending value for the x-axis.
    :param x_step: Step size for the x-axis.
    :param y_start: Starting value for the y-axis.
    :param y_end: Ending value for the y-axis.
    :param y_step: Step size for the y-axis.
    :return: A tuple of numpy arrays representing the grid pattern in x and y axes.
    """
    x_pattern = np.arange(x_start, x_end + x_step, x_step)
    y_pattern = np.arange(y_start, y_end + y_step, y_step)

    grid_points = np.array(np.meshgrid(x_pattern, y_pattern)).T.reshape(-1, 2)
    return grid_points

def load_pattern(pattern):
    """
    Load a pattern based on the provided configuration.
    Pass a dictionary with keys 'linear' or 'grid' to specify the pattern type.
    """
    if isinstance(pattern, dict):
        if 'linear' in pattern:
            params = pattern['linear']
            return create_linear_pattern(
                start=params.get('start', 0),
                end=params.get('end', 100),
                step=params.get('step', 10)
            )
        elif 'grid' in pattern:
            params = pattern['grid']
            return create_grid_pattern(
                x_start=params.get('x_start', 0),
                x_end=params.get('x_end', 100),
                x_step=params.get('x_step', 10),
                y_start=params.get('y_start', 0),
                y_end=params.get('y_end', 100),
                y_step=params.get('y_step', 10)
            )
        else:
            raise ValueError(f"Pattern key '{list(pattern.keys())[0]}' not found.")
    else:
        raise ValueError("Pattern must be a dictionary.")